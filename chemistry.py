"""
Hydronium v1.0 - Aqueous Chemistry, Davies Scaling, Boron Equilibrium & Compliance Module
Implements:
- Electroneutrality / Ion Balance (CBE%)
- Davies activity coefficient model for CaSO4, SrSO4, BaSO4 saturation
- Temperature-dependent amorphous SiO2 solubility & ASTM D3739 LSI
- Van't Hoff ionic osmotic pressure
- pH/Temperature-dependent Boric Acid / Borate equilibrium & rejection
- Regulatory compliance against OMS, DS-031 Peru, ECA Cat. 3, Agro-Export & Industrial norms
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import math
import numpy as np

from .i18n import tr


# Atomic / Molar masses (g/mol) and charges
MW = {
    "Ca": 40.078,
    "Mg": 24.305,
    "Na": 22.990,
    "K": 39.098,
    "Sr": 87.620,
    "Ba": 137.327,
    "Cl": 35.453,
    "SO4": 96.060,
    "HCO3": 61.017,
    "CO3": 60.009,
    "NO3": 62.005,
    "F": 18.998,
    "SiO2": 60.084,
}


@dataclass
class WaterSample:
    well_id: str = "POZO-01"
    is_quick_mode: bool = False
    pH: float = 7.4
    Temp_C: float = 22.0
    TDS: float = 1500.0
    EC_uScm: Optional[float] = None
    # Major ions (mg/L)
    Ca: float = 110.0
    Mg: float = 45.0
    Na: float = 320.0
    K: float = 18.0
    Sr: float = 1.0
    Ba: float = 0.04
    Cl: float = 480.0
    SO4: float = 340.0
    HCO3: float = 140.0
    CO3: float = 0.0
    NO3: float = 15.0
    F: float = 0.5
    SiO2: float = 35.0
    # Trace / Fouling / Regulated species (mg/L)
    B: float = 1.2
    As: float = 0.008
    Fe: float = 0.02
    Mn: float = 0.01
    Al: float = 0.01
    Cl2: float = 0.0
    SDI: float = 3.0
    Turbidity_NTU: float = 0.8
    # Well & site metadata
    Prof_m: float = 45.0
    Drawdown_m: float = 10.0
    Zona: str = "General"
    missing_params: List[str] = field(default_factory=list)

    @classmethod
    def from_quick_mode(
        cls,
        well_id: str,
        tds_mgL: float,
        pH: float = 7.4,
        temp_c: float = 22.0,
        prof_m: float = 45.0,
        drawdown_m: float = 10.0,
        sdi: float = 3.0,
        cl2: float = 0.0,
        boron: float = 0.5,
        silica: float = 25.0,
    ) -> "WaterSample":
        """
        Synthesize an electrically balanced brackish reference water from TDS alone
        (approx. 70% NaCl + 20% CaSO4 + 10% Ca/Mg-HCO3 equivalent by mass).
        """
        tds = max(float(tds_mgL), 50.0)
        # Charge-balanced fractions scaled to TDS
        ca = 0.080 * tds
        mg = 0.028 * tds
        na = 0.220 * tds
        k = 0.010 * tds
        cl = 0.340 * tds
        so4 = 0.215 * tds
        # Balance HCO3 to close electroneutrality
        cat_meq = ca / 20.039 + mg / 12.1525 + na / 22.990 + k / 39.098
        ani_meq = cl / 35.453 + so4 / 48.030
        hco3 = max((cat_meq - ani_meq) * 61.017, 25.0)
        return cls(
            well_id=well_id,
            is_quick_mode=True,
            pH=pH,
            Temp_C=temp_c,
            TDS=tds,
            EC_uScm=tds / 0.65,
            Ca=round(ca, 2),
            Mg=round(mg, 2),
            Na=round(na, 2),
            K=round(k, 2),
            Sr=round(0.0005 * tds, 3),
            Ba=0.02,
            Cl=round(cl, 2),
            SO4=round(so4, 2),
            HCO3=round(hco3, 2),
            CO3=0.0,
            NO3=5.0,
            F=0.3,
            SiO2=silica,
            B=boron,
            As=0.002,
            Fe=0.01,
            Mn=0.005,
            Al=0.005,
            Cl2=cl2,
            SDI=sdi,
            Turbidity_NTU=0.8,
            Prof_m=prof_m,
            Drawdown_m=drawdown_m,
            missing_params=["Lab_Ions_Estimated_From_TDS"],
        )


@dataclass
class IonBalanceResult:
    cations_meqL: float
    anions_meqL: float
    cbe_pct: float
    status: str  # "OK", "WARNING", "CRITICAL"


@dataclass
class ScalingMetrics:
    recovery_Y: float
    cf: float
    ionic_strength: float
    CaSO4_sat_pct: float
    SrSO4_sat_pct: float
    BaSO4_sat_pct: float
    SiO2_conc_mgL: float
    SiO2_solubility_mgL: float
    SiO2_sat_pct: float
    LSI_conc: float
    pH_conc: float
    within_limits: bool
    limiting_factor_code: str


def compute_ion_balance(w: WaterSample) -> IonBalanceResult:
    """Compute Charge Balance Error: CBE% = 100 * (sum_cat - sum_ani) / (sum_cat + sum_ani)."""
    cat = (
        2.0 * w.Ca / MW["Ca"]
        + 2.0 * w.Mg / MW["Mg"]
        + 1.0 * w.Na / MW["Na"]
        + 1.0 * w.K / MW["K"]
        + 2.0 * w.Sr / MW["Sr"]
        + 2.0 * w.Ba / MW["Ba"]
    )
    ani = (
        1.0 * w.Cl / MW["Cl"]
        + 2.0 * w.SO4 / MW["SO4"]
        + 1.0 * w.HCO3 / MW["HCO3"]
        + 2.0 * w.CO3 / MW["CO3"]
        + 1.0 * w.NO3 / MW["NO3"]
        + 1.0 * w.F / MW["F"]
    )
    denom = cat + ani
    cbe = 100.0 * (cat - ani) / denom if denom > 1e-9 else 0.0
    abs_cbe = abs(cbe)
    status = "OK" if abs_cbe <= 5.0 else ("WARNING" if abs_cbe <= 10.0 else "CRITICAL")
    return IonBalanceResult(
        cations_meqL=round(cat, 3),
        anions_meqL=round(ani, 3),
        cbe_pct=round(cbe, 2),
        status=status,
    )


def compute_ionic_osmotic_pressure_bar(w: WaterSample, temp_c: Optional[float] = None) -> float:
    """
    Van't Hoff osmotic pressure using ionic molalities (mol/L) and practical osmotic
    coefficient phi = 0.92 for brackish water. R = 0.083145 L*bar/(mol*K).
    """
    T_k = (w.Temp_C if temp_c is None else temp_c) + 273.15
    mol_sum = (
        w.Ca / (MW["Ca"] * 1000.0)
        + w.Mg / (MW["Mg"] * 1000.0)
        + w.Na / (MW["Na"] * 1000.0)
        + w.K / (MW["K"] * 1000.0)
        + w.Cl / (MW["Cl"] * 1000.0)
        + w.SO4 / (MW["SO4"] * 1000.0)
        + w.HCO3 / (MW["HCO3"] * 1000.0)
        + w.NO3 / (MW["NO3"] * 1000.0)
    )
    if mol_sum < 1e-5:
        # Fallback approximation: ~0.75 bar per 1,000 mg/L TDS
        return 0.00075 * max(w.TDS, 0.0) * (T_k / 298.15)
    return 0.92 * mol_sum * 0.083145 * T_k


def compute_scaling_at_recovery(
    w: WaterSample,
    recovery_Y: float,
    use_antiscalant: bool = True,
    temp_c: Optional[float] = None,
) -> ScalingMetrics:
    """
    Evaluate concentrate scaling indices at recovery Y using Davies ionic activity model.
    Limits:
      - With modern antiscalant: CaSO4 <= 230%, SrSO4 <= 800%, BaSO4 <= 6000%, SiO2 <= 220 mg/L, LSI <= 2.5
      - Without antiscalant:     CaSO4 <= 100%, SrSO4 <= 100%, BaSO4 <= 100%,  SiO2 <= solubility, LSI <= 0.0
    """
    T_c = w.Temp_C if temp_c is None else temp_c
    Y = float(np.clip(recovery_Y, 0.05, 0.92))
    CF = 1.0 / (1.0 - Y)

    # Concentrate molalities (mol/L, conservative assuming ~100% rejection of scalants)
    Ca_c = max(w.Ca, 0.0) * CF / (MW["Ca"] * 1000.0)
    Mg_c = max(w.Mg, 0.0) * CF / (MW["Mg"] * 1000.0)
    Na_c = max(w.Na, 0.0) * CF / (MW["Na"] * 1000.0)
    K_c = max(w.K, 0.0) * CF / (MW["K"] * 1000.0)
    Sr_c = max(w.Sr, 0.0) * CF / (MW["Sr"] * 1000.0)
    Ba_c = max(w.Ba, 0.0) * CF / (MW["Ba"] * 1000.0)
    Cl_c = max(w.Cl, 0.0) * CF / (MW["Cl"] * 1000.0)
    SO4_c = max(w.SO4, 0.0) * CF / (MW["SO4"] * 1000.0)
    HCO3_c = max(w.HCO3, 0.0) * CF / (MW["HCO3"] * 1000.0)
    NO3_c = max(w.NO3, 0.0) * CF / (MW["NO3"] * 1000.0)

    # Ionic strength (mol/L)
    I = 0.5 * (
        4.0 * Ca_c + 4.0 * Mg_c + Na_c + K_c + 4.0 * Sr_c + 4.0 * Ba_c
        + Cl_c + 4.0 * SO4_c + HCO3_c + NO3_c
    )
    I_eff = float(np.clip(I, 1e-6, 0.8))
    sqrtI = math.sqrt(I_eff)
    A_dh = 0.509 + 0.0008 * (T_c - 25.0)
    log_g1 = -A_dh * (sqrtI / (1.0 + sqrtI) - 0.3 * I_eff)
    g2 = 10.0 ** (4.0 * log_g1)  # divalent activity coefficient

    # Solubility products Ksp (25°C thermodynamic constants)
    caso4_sat = 100.0 * (Ca_c * g2 * SO4_c * g2) / 3.14e-5
    srso4_sat = 100.0 * (Sr_c * g2 * SO4_c * g2) / 3.44e-7
    baso4_sat = 100.0 * (Ba_c * g2 * SO4_c * g2) / 1.08e-10

    # Amorphous silica solubility vs. Temperature (~100 mg/L at 20C, 120 at 25C, 140 at 30C)
    sio2_sol = max(70.0, 120.0 + 4.0 * (T_c - 25.0))
    sio2_conc = max(w.SiO2, 0.0) * CF
    sio2_sat = 100.0 * sio2_conc / sio2_sol

    # Concentrate pH & Langelier Saturation Index (ASTM D3739)
    pH_conc = min(w.pH + math.log10(CF), 11.5)
    tds_conc = max(w.TDS * CF, 10.0)
    ca_as_caco3 = max(w.Ca * CF * 2.497, 0.5)
    alk_as_caco3 = max(w.HCO3 * CF * 0.8202, 0.5)
    if w.HCO3 <= 1.0 or w.Ca <= 1.0 or w.pH < 4.5:
        lsi_conc = -3.0
    else:
        A_lsi = (math.log10(tds_conc) - 1.0) / 10.0
        B_lsi = -13.12 * math.log10(T_c + 273.15) + 34.55
        C_lsi = math.log10(ca_as_caco3) - 0.4
        D_lsi = math.log10(alk_as_caco3)
        pHs = (9.3 + A_lsi + B_lsi) - (C_lsi + D_lsi)
        lsi_conc = pH_conc - pHs

    # Evaluate against thresholds
    if use_antiscalant:
        lim_caso4, lim_srso4, lim_baso4, lim_sio2_mg, lim_lsi = 230.0, 800.0, 6000.0, 220.0, 2.5
    else:
        lim_caso4, lim_srso4, lim_baso4, lim_sio2_mg, lim_lsi = 100.0, 100.0, 100.0, sio2_sol, 0.0

    ratios = {
        "lim_caso4": caso4_sat / lim_caso4,
        "lim_srso4": srso4_sat / lim_srso4,
        "lim_baso4": baso4_sat / lim_baso4,
        "lim_sio2": sio2_conc / lim_sio2_mg,
        "lim_lsi": (lsi_conc / lim_lsi) if lim_lsi > 0 else (1.5 if lsi_conc > 0 else 0.0),
    }
    within = all(r <= 1.0 for r in ratios.values())
    top_factor = max(ratios, key=ratios.get)

    return ScalingMetrics(
        recovery_Y=round(Y, 3),
        cf=round(CF, 2),
        ionic_strength=round(I, 4),
        CaSO4_sat_pct=round(caso4_sat, 1),
        SrSO4_sat_pct=round(srso4_sat, 1),
        BaSO4_sat_pct=round(baso4_sat, 1),
        SiO2_conc_mgL=round(sio2_conc, 1),
        SiO2_solubility_mgL=round(sio2_sol, 1),
        SiO2_sat_pct=round(sio2_sat, 1),
        LSI_conc=round(lsi_conc, 2),
        pH_conc=round(pH_conc, 2),
        within_limits=within,
        limiting_factor_code=top_factor,
    )


def compute_boron_rejection_and_permeate(
    boron_feed_mgL: float,
    pH: float,
    temp_c: float,
    neutral_rejection_pct: float = 52.0,
) -> Dict[str, float]:
    """
    Model Boric Acid (H3BO3) <-> Borate (B(OH)4-) equilibrium vs. pH & Temperature.
    Neutral H3BO3 passes BWRO easily (~45-62% rejection); charged B(OH)4- rejects ~98%.
    """
    pKa_B = 9.24 - 0.008 * (temp_c - 25.0)
    alpha_borate = 1.0 / (1.0 + 10.0 ** (pKa_B - pH))
    rej_neutral = float(np.clip((neutral_rejection_pct / 100.0) - 0.015 * (temp_c - 25.0), 0.25, 0.90))
    rej_total = (1.0 - alpha_borate) * rej_neutral + alpha_borate * 0.985
    b_perm = max(boron_feed_mgL, 0.0) * (1.0 - rej_total)
    return {
        "pKa_B": round(pKa_B, 2),
        "alpha_borate_pct": round(alpha_borate * 100.0, 1),
        "boron_rejection_pct": round(rej_total * 100.0, 1),
        "boron_permeate_mgL": round(b_perm, 3),
    }


def evaluate_norm_compliance(
    permeate_quality: Dict[str, float],
    norm_key: str,
    norms_catalog: Dict[str, Any],
) -> Dict[str, Any]:
    """Check calculated permeate quality against selected regulatory/agronomic standard."""
    norm = norms_catalog.get(norm_key, list(norms_catalog.values())[0])
    limits = norm["limits_mgL"]
    checks = []
    all_pass = True
    failed_params = []

    for param, limit_val in limits.items():
        if param == "pH_min":
            val = permeate_quality.get("pH", 6.5)
            passed = val >= limit_val
            checks.append({"parameter": "pH (min)", "permeate": round(val, 2), "limit": f">= {limit_val}", "pass": passed})
            if not passed:
                all_pass = False
                failed_params.append("pH_min")
        elif param == "pH_max":
            val = permeate_quality.get("pH", 6.5)
            passed = val <= limit_val
            checks.append({"parameter": "pH (max)", "permeate": round(val, 2), "limit": f"<= {limit_val}", "pass": passed})
            if not passed:
                all_pass = False
                failed_params.append("pH_max")
        elif param in permeate_quality:
            val = float(permeate_quality[param])
            passed = val <= float(limit_val)
            checks.append({
                "parameter": param,
                "permeate": round(val, 4 if val < 0.1 else 2),
                "limit": f"<= {limit_val}",
                "pass": passed,
            })
            if not passed:
                all_pass = False
                failed_params.append(param)

    return {
        "norm_key": norm_key,
        "norm_name_es": norm.get("name_es", norm_key),
        "norm_name_en": norm.get("name_en", norm_key),
        "all_pass": all_pass,
        "failed_params": failed_params,
        "checks": checks,
    }


def generate_expert_alerts(
    w: WaterSample,
    ion_balance: IonBalanceResult,
    scaling: ScalingMetrics,
    boron_perm_mgL: float,
    norm_compliance: Dict[str, Any],
    lang: str = "es",
) -> Dict[str, Any]:
    """
    Expert pretreatment & guardrail evaluator.
    Returns traffic-light status ('GREEN', 'AMBER', 'RED'), alert list, and boolean flags.
    """
    alerts: List[Dict[str, str]] = []
    flags = {
        "needs_dechlor": w.Cl2 >= 0.1,
        "needs_neutralization": w.pH < 5.0 or w.pH > 10.0,
        "needs_fe_removal": (w.Fe > 0.05) or (w.Mn > 0.05) or (w.Al > 0.05),
        "needs_as_oxidation": w.As > 0.010,
        "needs_boron_polishing": "B" in norm_compliance.get("failed_params", []),
        "needs_uf_pre": (w.SDI > 4.0) or (w.Turbidity_NTU > 1.0),
        "is_high_salinity": w.TDS > 6000.0,
        "is_scaling_critical": not scaling.within_limits or scaling.BaSO4_sat_pct > 5000.0,
    }

    severity_rank = 0  # 0=GREEN, 1=AMBER, 2=RED

    def add_alert(sev: str, code: str):
        nonlocal severity_rank
        alerts.append({"severity": sev, "code": code, "message": tr(code, lang)})
        if sev == "RED":
            severity_rank = max(severity_rank, 2)
        elif sev == "AMBER":
            severity_rank = max(severity_rank, 1)

    if not w.is_quick_mode:
        if ion_balance.status == "CRITICAL":
            add_alert("RED", "alert_cbe_crit")
        elif ion_balance.status == "WARNING":
            add_alert("AMBER", "alert_cbe_warn")

    if "SiO2" in w.missing_params:
        add_alert("AMBER", "alert_missing_sio2")
    if "Ba" in w.missing_params:
        add_alert("AMBER", "alert_missing_ba")
    if "Fe" in w.missing_params:
        add_alert("AMBER", "alert_missing_fe")

    if flags["needs_dechlor"]:
        add_alert("RED", "alert_cl2")
    if flags["needs_neutralization"]:
        add_alert("RED", "alert_ph_acid")
    if flags["is_high_salinity"]:
        add_alert("RED", "alert_tds_high")
    if flags["needs_fe_removal"]:
        add_alert("RED" if w.Fe > 0.3 else "AMBER", "alert_fe_high")
    if flags["needs_as_oxidation"]:
        add_alert("AMBER", "alert_as_high")
    if flags["needs_boron_polishing"]:
        add_alert("AMBER", "alert_boron_fail")
    if flags["needs_uf_pre"]:
        add_alert("AMBER", "alert_sdi_high")
    if scaling.BaSO4_sat_pct > 4500.0:
        add_alert("RED" if scaling.BaSO4_sat_pct > 6000.0 else "AMBER", "alert_baso4_crit")
    if scaling.SiO2_conc_mgL > 200.0 or not scaling.within_limits:
        add_alert("RED" if not scaling.within_limits else "AMBER", "alert_sio2_crit")

    status_code = "GREEN" if severity_rank == 0 else ("AMBER" if severity_rank == 1 else "RED")
    status_label = tr(f"status_{status_code.lower()}", lang)
    return {
        "status_code": status_code,
        "status_label": status_label,
        "flags": flags,
        "alerts": alerts,
    }
