"""
Hydronium v1.0 - ETL & Geodetic Rescue Module (etl_geo.py)
Handles heterogeneous lab Excel/CSV ingestion, automatic unit/species normalization
(ug/L -> mg/L, Si -> SiO2, NO3-N -> NO3, <LD censoring), and PSAD56 <-> WGS84
geodetic rescue with composite key (Zona + IRHS) and PR_m sanitization.
"""
from __future__ import annotations

import io
import re
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


# Canonical column synonym map (lowercase normalized -> canonical name)
COLUMN_SYNONYMS: Dict[str, List[str]] = {
    "Well_ID": ["pozo", "well", "well_id", "estacion", "station", "analyte symbol", "muestra", "sample", "codigo", "id"],
    "IRHS": ["irhs", "cod_irhs", "codigo_irhs"],
    "Zona": ["zona", "zona_clean", "zone", "sector"],
    "X": ["x", "x_utm", "este", "east", "easting", "utm_x"],
    "Y": ["y", "y_utm", "norte", "north", "northing", "utm_y"],
    "Z": ["z", "z_msnm", "cota", "elevacion", "elevation"],
    "PR": ["pr", "pr_m", "punto_ref"],
    "Prof_m": ["prof_m", "profundidad", "depth", "depth_m", "nivel_estatico", "2024 ii", "2024_ii"],
    "pH": ["ph", "ph_campo", "ph_lab"],
    "Temp_C": ["temp", "temp_c", "temperatura", "t", "t_c", "temperature", "temp (°c)"],
    "EC_uScm": ["ce", "ec", "ce_uscm", "ec_uscm", "conductividad", "conductivity", "ce (us/cm)"],
    "TDS": ["tds", "std", "std_mg_l", "std_final_mgl", "solidos_disueltos", "tds_mgl"],
    "Ca": ["ca", "ca2+", "calcio", "calcium"],
    "Mg": ["mg", "mg2+", "magnesio", "magnesium"],
    "Na": ["na", "na+", "sodio", "sodium"],
    "K": ["k", "k+", "potasio", "potassium"],
    "Sr": ["sr", "sr2+", "estroncio", "strontium"],
    "Ba": ["ba", "ba2+", "bario", "barium"],
    "Cl": ["cl", "cl-", "cloruro", "cloruros", "chloride"],
    "SO4": ["so4", "so42-", "sulfato", "sulfatos", "sulfate"],
    "HCO3": ["hco3", "hco3-", "bicarbonato", "bicarbonatos", "bicarbonate", "alcalinidad"],
    "CO3": ["co3", "co32-", "carbonato", "carbonate"],
    "NO3": ["no3", "no3-", "nitrato", "nitratos", "nitrate"],
    "NO3_N": ["no3 (as n)", "no3_n", "n-no3", "no3-n", "nitrate as n"],
    "F": ["f", "f-", "fluoruro", "fluoride"],
    "SiO2": ["sio2", "silice", "silica"],
    "Si": ["si", "silicio", "silicon"],
    "B": ["b", "boro", "boron"],
    "As": ["as", "arsenico", "arsenic"],
    "Fe": ["fe", "hierro", "iron"],
    "Mn": ["mn", "manganeso", "manganese"],
    "Al": ["al", "aluminio", "aluminum", "aluminium"],
    "Cl2": ["cl2", "cloro_libre", "free_chlorine", "cloro"],
    "SDI": ["sdi", "sdi15"],
    "Turbidity": ["turbidez", "turbidity", "ntu"],
    "Li": ["li", "litio", "lithium"],
}

NUMERIC_SPECIES = [
    "X", "Y", "Z", "PR", "Prof_m", "pH", "Temp_C", "EC_uScm", "TDS",
    "Ca", "Mg", "Na", "K", "Sr", "Ba", "Cl", "SO4", "HCO3", "CO3",
    "NO3", "NO3_N", "F", "SiO2", "Si", "B", "As", "Fe", "Mn", "Al",
    "Cl2", "SDI", "Turbidity", "Li",
]


def _clean_colname(col: Any) -> str:
    s = str(col).strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def _strip_unit_from_header(col_clean: str) -> Tuple[str, Optional[str]]:
    """Extract embedded unit like 'As (ug/L)' or 'Ca [mg/L]'."""
    unit = None
    m = re.search(r"[\(\[]\s*(ug/l|µg/l|μg/l|ppb|mg/l|ppm|us/cm|µs/cm|°c|c)\s*[\)\]]", col_clean)
    if m:
        unit = m.group(1)
        col_clean = re.sub(r"\s*[\(\[].*?[\)\]]", "", col_clean).strip()
    return col_clean, unit


def _parse_numeric_with_ld(val: Any) -> Tuple[float, bool]:
    """Parse numeric value handling censored '<0.01' -> (0.005, True)."""
    if pd.isna(val):
        return np.nan, False
    if isinstance(val, (int, float, np.number)):
        return float(val), False
    s = str(val).strip().replace(",", ".")
    if not s or s.lower() in {"nd", "n.d.", "bdl", "-", "na", "nan"}:
        return np.nan, False
    m = re.match(r"^[<≤]\s*([0-9]*\.?[0-9]+)", s)
    if m:
        return 0.5 * float(m.group(1)), True
    try:
        return float(s), False
    except ValueError:
        return np.nan, False


def _detect_unit_row(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Detect if row 0 is a unit metadata row (like Actlabs: 'ug/L', 'mg/L', 'Unit Symbol')."""
    if len(df) < 2:
        return df, {}
    first_row = df.iloc[0].astype(str).str.lower().str.strip()
    unit_hits = first_row.str.contains(r"^(ug/l|µg/l|μg/l|mg/l|ppm|ppb|unit|us/cm|µs/cm)", regex=True).sum()
    if unit_hits >= 3:
        units_map = {str(col): str(df.iloc[0][col]).strip().lower() for col in df.columns}
        return df.iloc[1:].reset_index(drop=True), units_map
    return df, {}


def _map_columns(columns: List[Any], unit_row_map: Dict[str, str]) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Map raw column names to canonical names and capture detected units."""
    rename_map: Dict[str, str] = {}
    detected_units: Dict[str, str] = {}
    used_canon = set()

    # Special handling for Actlabs-style Unnamed: 1/2/3 when Analyte Symbol is present
    raw_strs = [str(c) for c in columns]
    if any(_clean_colname(c) == "analyte symbol" for c in raw_strs):
        for idx, c in enumerate(raw_strs):
            cl = _clean_colname(c)
            if cl == "analyte symbol":
                rename_map[c] = "Well_ID"
                used_canon.add("Well_ID")
            elif cl == "unnamed: 1" and "X" not in used_canon:
                rename_map[c] = "X"
                used_canon.add("X")
            elif cl == "unnamed: 2" and "Y" not in used_canon:
                rename_map[c] = "Y"
                used_canon.add("Y")
            elif cl == "unnamed: 3" and "IRHS" not in used_canon:
                rename_map[c] = "IRHS"
                used_canon.add("IRHS")

    for raw_col in raw_strs:
        if raw_col in rename_map:
            continue
        c_clean = _clean_colname(raw_col)
        c_base, hdr_unit = _strip_unit_from_header(c_clean)
        row_unit = unit_row_map.get(raw_col, "")
        unit_final = hdr_unit or (row_unit if row_unit and row_unit != "nan" else None)

        matched_canon = None
        for canon, syns in COLUMN_SYNONYMS.items():
            if canon in used_canon:
                continue
            if c_clean in syns or c_base in syns:
                matched_canon = canon
                break

        if matched_canon:
            rename_map[raw_col] = matched_canon
            used_canon.add(matched_canon)
            if unit_final:
                detected_units[matched_canon] = unit_final

    return rename_map, detected_units


def ingest_lab_dataframe(
    raw_df: pd.DataFrame,
    dataset_label: str = "Uploaded_Lab",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Normalize a raw laboratory DataFrame into Hydronium canonical schema (all ions in mg/L).
    Returns (clean_df, audit_report).
    """
    df = raw_df.copy()
    df = df.dropna(how="all").reset_index(drop=True)

    df, unit_row_map = _detect_unit_row(df)
    rename_map, detected_units = _map_columns(list(df.columns), unit_row_map)
    df = df.rename(columns=rename_map)

    if "Well_ID" not in df.columns:
        df["Well_ID"] = [f"W-{i+1:03d}" for i in range(len(df))]
    else:
        df["Well_ID"] = df["Well_ID"].astype(str).str.strip()
        df = df[df["Well_ID"].notna() & (df["Well_ID"] != "") & (df["Well_ID"].str.lower() != "nan")].reset_index(drop=True)

    censored_counts: Dict[str, int] = {}
    conversions_applied: List[str] = []

    # Parse numeric columns + censored values
    for col in NUMERIC_SPECIES:
        if col in df.columns:
            parsed = df[col].apply(_parse_numeric_with_ld)
            df[col] = [p[0] for p in parsed]
            n_cens = sum(1 for p in parsed if p[1])
            if n_cens > 0:
                censored_counts[col] = n_cens

    # Apply ug/L (or ppb) -> mg/L conversions
    for col, u in detected_units.items():
        if col in df.columns and any(tok in u for tok in ["ug/l", "µg/l", "μg/l", "ppb"]):
            df[col] = df[col] / 1000.0
            conversions_applied.append(f"{col}: {u} -> mg/L (/1000)")

    # Convert elemental Si -> SiO2 if SiO2 is missing
    if "SiO2" not in df.columns and "Si" in df.columns:
        df["SiO2"] = df["Si"] * (60.084 / 28.085)
        conversions_applied.append("Si -> SiO2 (* 2.1394)")

    # Convert NO3 (as N) -> NO3 if NO3 is missing
    if "NO3" not in df.columns and "NO3_N" in df.columns:
        df["NO3"] = df["NO3_N"] * 4.4268
        conversions_applied.append("NO3(as N) -> NO3 (* 4.4268)")

    # Compute TDS if missing or partially missing
    major_ions_present = all(c in df.columns for c in ["Ca", "Mg", "Na", "Cl", "SO4", "HCO3"])
    if major_ions_present:
        k_val = df["K"].fillna(0.0) if "K" in df.columns else 0.0
        no3_val = df["NO3"].fillna(0.0) if "NO3" in df.columns else 0.0
        sio2_val = df["SiO2"].fillna(0.0) if "SiO2" in df.columns else 0.0
        tds_calc = (
            df["Ca"].fillna(0.0)
            + df["Mg"].fillna(0.0)
            + df["Na"].fillna(0.0)
            + k_val
            + df["Cl"].fillna(0.0)
            + df["SO4"].fillna(0.0)
            + df["HCO3"].fillna(0.0) * 0.4917
            + no3_val
            + sio2_val
        )
        if "TDS" not in df.columns:
            df["TDS"] = tds_calc
            conversions_applied.append("TDS calculated from major ions")
        else:
            df["TDS"] = df["TDS"].fillna(tds_calc)
    elif "TDS" not in df.columns and "EC_uScm" in df.columns:
        df["TDS"] = df["EC_uScm"] * 0.65
        conversions_applied.append("TDS estimated from EC (* 0.65)")

    # Normalize IRHS and Zona if present
    if "IRHS" in df.columns:
        df["IRHS_clean"] = (
            df["IRHS"]
            .astype(str)
            .str.strip()
            .str.split()
            .str[0]
            .str.upper()
            .str.replace(r"\.0$", "", regex=True)
        )
    if "Zona" in df.columns:
        df["Zona_clean"] = df["Zona"].astype(str).str.strip().str.upper()

    # Check missing critical parameters
    critical_check = ["SiO2", "Ba", "Fe", "B", "As", "Temp_C", "Ca", "SO4", "HCO3"]
    missing_params = [c for c in critical_check if c not in df.columns or df[c].isna().all()]

    audit = {
        "dataset_label": dataset_label,
        "rows_loaded": int(len(df)),
        "columns_mapped": rename_map,
        "detected_units": detected_units,
        "conversions_applied": conversions_applied,
        "censored_ld_counts": censored_counts,
        "missing_critical_params": missing_params,
    }
    return df, audit


def read_tabular_file(
    file_obj: Union[str, io.BytesIO],
    filename: str = "data.xlsx",
    sheet_name: Union[int, str] = 0,
    header: int = 0,
) -> pd.DataFrame:
    """Read Excel (.xlsx/.xls) or CSV safely."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        return pd.read_csv(file_obj)
    return pd.read_excel(file_obj, sheet_name=sheet_name, header=header)


def rescue_piezometry_datum(
    wells_df: pd.DataFrame,
    piezo_df: pd.DataFrame,
    dx_psad_minus_wgs: float = 195.0,
    dy_psad_minus_wgs: float = 363.0,
    direct_tol_m: float = 80.0,
    shift_tol_m: float = 80.0,
    key_tol_m: float = 600.0,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Phase 1 Geodetic Rescue:
    Matches wells_df (X, Y, optional Zona_clean/IRHS_clean) with piezo_df
    automatically detecting and correcting PSAD56 <-> WGS84 datum shifts (~415 m in Tacna/Peru),
    falling back to composite key (Zona + IRHS), and sanitizing PR_m (0 <= PR <= 3.0 m).
    """
    w = wells_df.copy()
    p = piezo_df.copy()

    # Auto-detect header row if ANA-style file (header on row 7 with 'X', 'Y', 'IRHS')
    if "X" not in p.columns and "Y" not in p.columns:
        for idx in range(min(12, len(p))):
            row_vals = [str(v).strip().upper() for v in p.iloc[idx].values]
            if "X" in row_vals and "Y" in row_vals:
                p.columns = [str(v).strip() for v in p.iloc[idx].values]
                p = p.iloc[idx + 1:].reset_index(drop=True)
                break

    # Identify key columns in piezo_df
    p_rename, _ = _map_columns(list(p.columns), {})
    p = p.rename(columns=p_rename)

    # Also detect most recent depth campaign column if Prof_m not mapped
    if "Prof_m" not in p.columns:
        year_cols = [c for c in p.columns if re.search(r"20\d{2}", str(c))]
        if year_cols:
            # Prefer latest column (e.g. '2024 II')
            year_cols_sorted = sorted(year_cols, key=lambda s: str(s), reverse=True)
            p["Prof_m"] = pd.to_numeric(p[year_cols_sorted[0]], errors="coerce")
            for fb in year_cols_sorted[1:4]:
                p["Prof_m"] = p["Prof_m"].fillna(pd.to_numeric(p[fb], errors="coerce"))

    for col in ["X", "Y", "Z", "PR", "Prof_m"]:
        if col in p.columns:
            p[col] = pd.to_numeric(p[col], errors="coerce")

    if "Zona" in p.columns:
        p["Zona_clean"] = p["Zona"].astype(str).str.strip().str.upper()
    if "IRHS" in p.columns:
        p["IRHS_clean"] = p["IRHS"].astype(str).str.strip().str.upper().str.replace(r"\.0$", "", regex=True)

    p_valid = p.dropna(subset=["X", "Y"]).reset_index(drop=True)
    if len(p_valid) == 0 or "X" not in w.columns or "Y" not in w.columns:
        return w, {"status": "skipped", "reason": "Missing X/Y coordinates in wells or piezometry table"}

    tree = cKDTree(p_valid[["X", "Y"]].values)
    results = []
    method_counts: Dict[str, int] = {}
    pr_negative_fixed = 0

    for _, row in w.iterrows():
        xr, yr = row.get("X", np.nan), row.get("Y", np.nan)
        zr = str(row.get("Zona_clean", "")).strip().upper()
        ir = str(row.get("IRHS_clean", "")).strip().upper()

        best_idx = None
        method = "Sin_Match"
        datum_flag = "Desconocido"
        dist_res = np.nan

        if pd.notna(xr) and pd.notna(yr):
            d0, i0 = tree.query([xr, yr])
            if d0 <= direct_tol_m:
                best_idx, method, datum_flag, dist_res = i0, "Espacial_Directo", "Mismo_Datum", float(d0)
            else:
                d1, i1 = tree.query([xr + dx_psad_minus_wgs, yr + dy_psad_minus_wgs])
                d2, i2 = tree.query([xr - dx_psad_minus_wgs, yr - dy_psad_minus_wgs])
                if d1 <= shift_tol_m and d1 <= d2:
                    best_idx, method, datum_flag, dist_res = i1, "Rescate_PSAD56_a_WGS84", "PSAD56_Corregido", float(d1)
                elif d2 <= shift_tol_m:
                    best_idx, method, datum_flag, dist_res = i2, "Rescate_WGS84_a_PSAD56", "WGS84_Corregido", float(d2)
                elif zr and ir and "Zona_clean" in p_valid.columns and "IRHS_clean" in p_valid.columns:
                    sub = p_valid[(p_valid["Zona_clean"] == zr) & (p_valid["IRHS_clean"] == ir)]
                    if len(sub) > 0:
                        dists = np.hypot(sub["X"] - xr, sub["Y"] - yr)
                        if dists.min() <= key_tol_m:
                            best_idx = int(dists.idxmin())
                            method, datum_flag, dist_res = "Llave_Zona_IRHS", "Validado_Llave", float(dists.min())

        method_counts[method] = method_counts.get(method, 0) + 1

        prof_val, z_val, pr_clean, pr_flag, cota_piez = np.nan, np.nan, 0.0, "Sin_Match", np.nan
        if best_idx is not None:
            prow = p_valid.iloc[best_idx]
            prof_val = prow.get("Prof_m", np.nan)
            z_val = prow.get("Z", np.nan)
            pr_raw = prow.get("PR", np.nan)
            if pd.notna(pr_raw) and 0.0 <= pr_raw <= 3.0:
                pr_clean = float(pr_raw)
                pr_flag = "OK"
            elif pd.notna(pr_raw) and pr_raw < 0.0:
                pr_clean = 0.0
                pr_flag = "PR_Negativo_Depurado"
                pr_negative_fixed += 1
            else:
                pr_clean = 0.0
                pr_flag = "PR_Ausente_Asumido_0"

            if pd.notna(z_val) and pd.notna(prof_val):
                cota_piez = float(z_val + pr_clean - prof_val)

        results.append({
            "Metodo_Rescate": method,
            "Datum_Detectado": datum_flag,
            "Dist_Residual_m": round(dist_res, 2) if pd.notna(dist_res) else np.nan,
            "Prof_Rescatada_m": round(float(prof_val), 2) if pd.notna(prof_val) else np.nan,
            "Z_Rescatada_msnm": round(float(z_val), 2) if pd.notna(z_val) else np.nan,
            "PR_Clean_m": pr_clean,
            "PR_Flag": pr_flag,
            "Cota_Piez_msnm": round(cota_piez, 2) if pd.notna(cota_piez) else np.nan,
        })

    df_res = pd.DataFrame(results)
    for col in df_res.columns:
        w[col] = df_res[col].values

    if "Prof_m" in w.columns:
        w["Prof_m"] = w["Prof_m"].fillna(w["Prof_Rescatada_m"])
    else:
        w["Prof_m"] = w["Prof_Rescatada_m"]

    n_total = len(w)
    n_matched = n_total - method_counts.get("Sin_Match", 0)
    n_prof = int(w["Prof_Rescatada_m"].notna().sum())
    summary = {
        "status": "ok",
        "total_wells": n_total,
        "matched_wells": n_matched,
        "match_rate_pct": round(100.0 * n_matched / max(n_total, 1), 1),
        "depth_coverage_count": n_prof,
        "depth_coverage_pct": round(100.0 * n_prof / max(n_total, 1), 1),
        "method_counts": method_counts,
        "pr_negative_sanitized": pr_negative_fixed,
    }
    return w, summary
