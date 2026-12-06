"""
Hydronium v1.0 - Hydraulic, Transport, Seasonal & Complete SEC Energy Module
Implements:
- Safe recovery solver constrained by Davies chemistry & hydraulic envelope
- FilmTec Solution-Diffusion transport (TCF, FF, polarization, NDP)
- Multi-stage element/vessel array sizing (4040 & 8040)
- Seasonal Winter/Summer dual-case verification (T_min pump vs. T_max permeate/Boron)
- Full SEC breakdown: Well Pumping + Pretreatment + RO (w/ & w/o ERD) + Auxiliaries
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import math
import numpy as np

from .catalog import MembraneSpec, load_norms
from .chemistry import (
    WaterSample,
    IonBalanceResult,
    ScalingMetrics,
    compute_ion_balance,
    compute_ionic_osmotic_pressure_bar,
    compute_scaling_at_recovery,
    compute_boron_rejection_and_permeate,
    evaluate_norm_compliance,
    generate_expert_alerts,
)
from .i18n import tr


# Source-based recommended design flux (LMH) from DuPont FilmTec guidelines
SOURCE_FLUX_LMH: Dict[str, Dict[str, Any]] = {
    "well_standard": {"label_es": "Agua de Pozo (SDI < 3)", "label_en": "Well Water (SDI < 3)", "flux_std": 25.0, "flux_cons": 21.0, "sdi_default": 2.5},
    "surface_uf": {"label_es": "Superficial con UF (SDI < 2.5)", "label_en": "Surface Water w/ UF (SDI < 2.5)", "flux_std": 26.0, "flux_cons": 22.0, "sdi_default": 2.0},
    "surface_conv": {"label_es": "Superficial Convencional (SDI < 5)", "label_en": "Surface Conventional (SDI < 5)", "flux_std": 21.0, "flux_cons": 17.5, "sdi_default": 4.2},
    "effluent_uf": {"label_es": "Efluente Tratado UF/MBR (SDI < 2.5)", "label_en": "Treated Effluent UF/MBR (SDI < 2.5)", "flux_std": 20.0, "flux_cons": 16.5, "sdi_default": 2.5},
    "high_salinity": {"label_es": "Alta Salinidad / Salobre Severa", "label_en": "High Salinity / Severe Brackish", "flux_std": 16.0, "flux_cons": 13.5, "sdi_default": 3.0},
}


@dataclass
class DesignConfig:
    target_permeate_m3h: float = 10.0
    profile: str = "standard"  # "standard", "conservative", "custom"
    source_type: str = "well_standard"
    use_antiscalant: bool = True
    evaluate_erd: bool = True
    norm_key: str = "DS031_PERU"
    # Seasonal dual-case
    evaluate_seasonal: bool = False
    temp_min_c: float = 16.0
    temp_max_c: float = 28.0
    # Custom overrides (used when profile == "custom")
    custom_recovery_Y: Optional[float] = None
    custom_flux_lmh: Optional[float] = None
    custom_ff: Optional[float] = None
    custom_elements_per_vessel: Optional[int] = None
    # Efficiencies
    eta_well_pump: float = 0.62
    eta_feed_pump: float = 0.72
    eta_hp_pump: float = 0.78
    eta_erd: float = 0.75
    lang: str = "es"


@dataclass
class PlantDesignResult:
    well_id: str
    membrane: MembraneSpec
    water: WaterSample
    ion_balance: IonBalanceResult
    scaling: ScalingMetrics
    # Flows & Mass Balance
    recovery_Y: float
    cf: float
    limiting_factor_code: str
    limiting_factor_label: str
    q_permeate_m3h: float
    q_feed_m3h: float
    q_concentrate_m3h: float
    mass_balance_err: float
    # Array & Hydraulics
    n_elements: int
    n_vessels: int
    elements_per_vessel: int
    n_stages: int
    stage_array_str: str
    actual_flux_lmh: float
    conc_flow_per_last_vessel_m3h: float
    crossflow_ok: bool
    # Transport & Pressure
    tcf_design: float
    pi_feed_bar: float
    pi_fc_wall_bar: float
    ndp_bar: float
    dp_vessels_bar: float
    p_feed_design_bar: float
    p_feed_sizing_bar: float  # governed by T_min if seasonal enabled
    hp_pump_kw: float
    feed_pump_kw: float
    well_pump_kw: float
    # Permeate Quality & Compliance
    permeate_quality: Dict[str, float]
    boron_details: Dict[str, float]
    norm_compliance: Dict[str, Any]
    seasonal_summary: Optional[Dict[str, Any]]
    # Complete Energy (SEC kWh/m3 permeate)
    erd_active: bool
    sec_pozo_kwh_m3: float
    sec_pretrat_kwh_m3: float
    sec_ro_sin_erd_kwh_m3: float
    sec_ro_con_erd_kwh_m3: float
    sec_erd_saved_kwh_m3: float
    sec_aux_kwh_m3: float
    sec_total_sin_erd_kwh_m3: float
    sec_total_con_erd_kwh_m3: float
    # Process Train & Expert Status
    train_label: str
    status_code: str
    status_label: str
    flags: Dict[str, bool]
    alerts: List[Dict[str, str]]


def compute_tcf(temp_c: float) -> float:
    """DuPont FilmTec Temperature Correction Factor."""
    K = 3020.0 if temp_c <= 25.0 else 2640.0
    return math.exp(K * (1.0 / 298.15 - 1.0 / (temp_c + 273.15)))


def solve_safe_recovery(
    w: WaterSample,
    use_antiscalant: bool = True,
    profile: str = "standard",
    temp_c: Optional[float] = None,
) -> tuple[float, ScalingMetrics, str]:
    """
    Find maximum safe recovery Y constrained simultaneously by hydraulic envelope
    and Davies concentrate scaling limits.
    """
    if w.TDS <= 1200.0:
        y_hyd_cap = 0.80 if profile == "conservative" else 0.82
    elif w.TDS <= 3000.0:
        y_hyd_cap = 0.75 if profile == "conservative" else 0.78
    elif w.TDS <= 6000.0:
        y_hyd_cap = 0.65 if profile == "conservative" else 0.68
    else:
        y_hyd_cap = 0.48 if profile == "conservative" else 0.52

    y_best = 0.45
    limiting_code = "lim_hydraulic"

    for y_try in np.arange(y_hyd_cap, 0.44, -0.01):
        y_val = round(float(y_try), 2)
        sc = compute_scaling_at_recovery(w, y_val, use_antiscalant=use_antiscalant, temp_c=temp_c)
        if sc.within_limits:
            y_best = y_val
            if y_best < y_hyd_cap - 0.005:
                sc_next = compute_scaling_at_recovery(
                    w, min(y_hyd_cap, y_best + 0.02), use_antiscalant=use_antiscalant, temp_c=temp_c
                )
                limiting_code = sc_next.limiting_factor_code
            else:
                limiting_code = "lim_hydraulic"
            return y_best, sc, limiting_code

    # Even at 45% scaling exceeds limits -> extreme case
    sc_min = compute_scaling_at_recovery(w, 0.45, use_antiscalant=use_antiscalant, temp_c=temp_c)
    return 0.45, sc_min, "lim_extreme"


def _size_array(
    q_perm_m3h: float,
    q_conc_m3h: float,
    recovery_Y: float,
    flux_target_lmh: float,
    membrane: MembraneSpec,
    custom_el_per_vessel: Optional[int] = None,
) -> Dict[str, Any]:
    """Size membrane elements, vessels, and stages checking cross-flow velocity."""
    n_el_raw = (q_perm_m3h * 1000.0) / max(flux_target_lmh * membrane.active_area_m2, 1e-6)
    n_el_min = max(1, int(math.ceil(n_el_raw)))

    if custom_el_per_vessel is not None and custom_el_per_vessel >= 1:
        el_per_v = int(custom_el_per_vessel)
    else:
        if membrane.size == "4040":
            el_per_v = 1 if n_el_min <= 2 else (2 if n_el_min <= 6 else 3)
        else:
            el_per_v = 3 if n_el_min <= 6 else (4 if n_el_min <= 12 else 6)

    n_vessels = max(1, int(math.ceil(n_el_min / el_per_v)))
    n_elements = n_vessels * el_per_v

    # Determine staging (1 stage vs. 2 stages for higher recovery)
    if recovery_Y >= 0.62 and n_vessels >= 3:
        n_stages = 2
        # Ideal staging ratio R = (1 / (1 - Y))^(1/2)
        R = math.sqrt(1.0 / (1.0 - recovery_Y))
        v_stage2 = max(1, int(round(n_vessels / (1.0 + R))))
        v_stage1 = max(v_stage2, n_vessels - v_stage2)
        n_vessels = v_stage1 + v_stage2
        n_elements = n_vessels * el_per_v
        stage_str = f"{v_stage1}:{v_stage2} ({el_per_v} el/v)"
        last_stage_vessels = v_stage2
    else:
        n_stages = 1
        stage_str = f"{n_vessels} x {el_per_v} el/v (1-Stage)"
        last_stage_vessels = n_vessels

    actual_flux_lmh = (q_perm_m3h * 1000.0) / (n_elements * membrane.active_area_m2)
    conc_per_last_vessel = q_conc_m3h / max(last_stage_vessels, 1)
    crossflow_ok = conc_per_last_vessel >= (0.85 * membrane.min_conc_flow_m3h)

    return {
        "n_elements": n_elements,
        "n_vessels": n_vessels,
        "elements_per_vessel": el_per_v,
        "n_stages": n_stages,
        "stage_array_str": stage_str,
        "actual_flux_lmh": round(actual_flux_lmh, 2),
        "conc_per_last_vessel": round(conc_per_last_vessel, 2),
        "crossflow_ok": crossflow_ok,
        "n_series_elements": el_per_v * n_stages,
    }


def _compute_transport_at_temp(
    w: WaterSample,
    membrane: MembraneSpec,
    recovery_Y: float,
    actual_flux_lmh: float,
    n_stages: int,
    n_series_elements: int,
    ff: float,
    temp_c: float,
) -> Dict[str, Any]:
    """Solution-diffusion pressure & permeate quality at a specific temperature."""
    tcf = compute_tcf(temp_c)
    pi_feed = compute_ionic_osmotic_pressure_bar(w, temp_c=temp_c)
    cf_avg = math.log(1.0 / (1.0 - recovery_Y)) / recovery_Y
    y_elem = 1.0 - (1.0 - recovery_Y) ** (1.0 / max(n_series_elements, 1))
    pf = math.exp(0.7 * y_elem)
    pi_fc_wall = pi_feed * cf_avg * pf

    ndp = actual_flux_lmh / max(membrane.aw_lmh_bar * tcf * ff, 1e-4)
    dp_vessels = 1.8 if n_stages >= 2 else 1.1
    p_perm_back = 0.5
    p_feed = pi_fc_wall + ndp + (dp_vessels / 2.0) + p_perm_back

    # Salt passage scales with temperature (~+3%/°C above 25°C) and CF_avg
    sp_nominal = max(1.0 - membrane.salt_rejection_pct / 100.0, 0.002)
    temp_sp_factor = max(0.55, 1.0 + 0.03 * (temp_c - 25.0))
    # Monovalent passes ~1.5x average, divalent ~0.4x average
    sp_avg = min(0.25, sp_nominal * temp_sp_factor * cf_avg)
    sp_mono = min(0.30, sp_avg * 1.35)
    sp_div = min(0.10, sp_avg * 0.45)

    # Boron dynamic equilibrium
    boron_info = compute_boron_rejection_and_permeate(
        w.B, w.pH, temp_c, neutral_rejection_pct=membrane.boron_rejection_neutral_pct
    )

    # Arsenic rejection: ~96% as As(V) if pre-oxidized, ~60% conservative if raw As(III) risk
    as_sp = 0.04 if w.As > 0.010 else 0.08

    # Permeate pH drops slightly as CO2 passes freely while HCO3 is rejected
    pH_perm = float(np.clip(w.pH - 0.9, 5.2, 8.2))

    permeate_q = {
        "TDS": round(w.TDS * sp_avg, 1),
        "Cl": round(w.Cl * sp_mono, 1),
        "SO4": round(w.SO4 * sp_div, 1),
        "Na": round(w.Na * sp_mono, 1),
        "NO3": round(w.NO3 * min(0.35, sp_mono * 1.8), 2),
        "B": boron_info["boron_permeate_mgL"],
        "As": round(w.As * as_sp, 4),
        "Fe": round(w.Fe * 0.02, 4),
        "Mn": round(w.Mn * 0.02, 4),
        "Al": round(w.Al * 0.02, 4),
        "pH": round(pH_perm, 2),
    }

    return {
        "tcf": round(tcf, 3),
        "pi_feed_bar": round(pi_feed, 3),
        "pi_fc_wall_bar": round(pi_fc_wall, 3),
        "ndp_bar": round(ndp, 2),
        "dp_vessels_bar": round(dp_vessels, 2),
        "p_feed_bar": round(p_feed, 2),
        "permeate_quality": permeate_q,
        "boron_details": boron_info,
    }


def simulate_ro_plant(
    water: WaterSample,
    membrane: MembraneSpec,
    config: DesignConfig,
    norms_catalog: Optional[Dict[str, Any]] = None,
) -> PlantDesignResult:
    """Execute complete end-to-end chemical, hydraulic, transport, seasonal & SEC simulation."""
    norms = norms_catalog if norms_catalog is not None else load_norms()
    lang = config.lang

    # 1. Ion Balance
    ion_bal = compute_ion_balance(water)

    # 2. Recovery & Davies Scaling
    if config.profile == "custom" and config.custom_recovery_Y is not None:
        Y = float(np.clip(config.custom_recovery_Y, 0.35, 0.88))
        scaling = compute_scaling_at_recovery(water, Y, use_antiscalant=config.use_antiscalant)
        limiting_code = scaling.limiting_factor_code if not scaling.within_limits else "lim_hydraulic"
    else:
        Y, scaling, limiting_code = solve_safe_recovery(
            water, use_antiscalant=config.use_antiscalant, profile=config.profile
        )

    # 3. Exact Mass Balance
    q_perm = max(float(config.target_permeate_m3h), 0.1)
    q_feed = q_perm / Y
    q_conc = q_feed - q_perm
    mass_err = abs(q_feed - (q_perm + q_conc)) / q_feed

    # 4. Flux & Fouling Factor from Design Profile
    src_meta = SOURCE_FLUX_LMH.get(config.source_type, SOURCE_FLUX_LMH["well_standard"])
    if config.profile == "conservative":
        flux_target = src_meta["flux_cons"]
        ff = 0.80
        pump_sf = 1.15
    elif config.profile == "custom":
        flux_target = config.custom_flux_lmh or src_meta["flux_std"]
        ff = config.custom_ff or 0.85
        pump_sf = 1.10
    else:
        flux_target = src_meta["flux_std"]
        ff = 0.85
        pump_sf = 1.10

    if water.TDS > 6000.0:
        flux_target = min(flux_target, 15.0)

    # 5. Array Sizing
    arr = _size_array(
        q_perm,
        q_conc,
        Y,
        flux_target,
        membrane,
        custom_el_per_vessel=config.custom_elements_per_vessel if config.profile == "custom" else None,
    )

    # 6. Transport at Design Temp + Optional Seasonal Dual-Case
    tr_design = _compute_transport_at_temp(
        water, membrane, Y, arr["actual_flux_lmh"], arr["n_stages"], arr["n_series_elements"], ff, water.Temp_C
    )

    p_feed_sizing = tr_design["p_feed_bar"]
    perm_for_compliance = tr_design["permeate_quality"]
    boron_for_compliance = tr_design["boron_details"]
    seasonal_summary = None

    if config.evaluate_seasonal:
        tr_winter = _compute_transport_at_temp(
            water, membrane, Y, arr["actual_flux_lmh"], arr["n_stages"], arr["n_series_elements"], ff, config.temp_min_c
        )
        tr_summer = _compute_transport_at_temp(
            water, membrane, Y, arr["actual_flux_lmh"], arr["n_stages"], arr["n_series_elements"], ff, config.temp_max_c
        )
        p_feed_sizing = max(tr_design["p_feed_bar"], tr_winter["p_feed_bar"])
        perm_for_compliance = tr_summer["permeate_quality"]
        boron_for_compliance = tr_summer["boron_details"]
        seasonal_summary = {
            "temp_min_c": config.temp_min_c,
            "temp_max_c": config.temp_max_c,
            "p_feed_winter_bar": tr_winter["p_feed_bar"],
            "p_feed_summer_bar": tr_summer["p_feed_bar"],
            "tds_perm_winter_mgL": tr_winter["permeate_quality"]["TDS"],
            "tds_perm_summer_mgL": tr_summer["permeate_quality"]["TDS"],
            "boron_perm_winter_mgL": tr_winter["permeate_quality"]["B"],
            "boron_perm_summer_mgL": tr_summer["permeate_quality"]["B"],
        }

    # 7. Regulatory Compliance & Expert Alerts
    compliance = evaluate_norm_compliance(perm_for_compliance, config.norm_key, norms)
    expert = generate_expert_alerts(
        water, ion_bal, scaling, boron_for_compliance["boron_permeate_mgL"], compliance, lang=lang
    )
    flags = expert["flags"]

    # 8. Complete SEC Energy Model (kWh/m3 permeate)
    h_din = max(water.Prof_m, 0.0) + max(water.Drawdown_m, 0.0)
    sec_pozo = (9810.0 * h_din) / (3.6e6 * config.eta_well_pump * Y) if h_din > 0 else 0.0

    p_pretrat_bar = 3.0
    sec_pretrat = (p_pretrat_bar * 1e5) / (3.6e6 * config.eta_feed_pump * Y)

    dp_hp_bar = max(tr_design["p_feed_bar"] - 2.5, 4.0)
    sec_ro_sin_erd = (dp_hp_bar * 1e5) / (3.6e6 * config.eta_hp_pump * Y)

    # Evaluate ERD on both Tren B and Tren C when P_feed >= 10 bar and reject >= 20%
    p_conc_bar = max(tr_design["p_feed_bar"] - tr_design["dp_vessels_bar"], 1.0)
    erd_viable = config.evaluate_erd and (tr_design["p_feed_bar"] >= 10.0) and ((1.0 - Y) >= 0.20)
    if erd_viable:
        sec_erd_saved = (p_conc_bar * 1e5 * (1.0 - Y) * config.eta_erd) / (3.6e6 * Y)
        sec_ro_con_erd = max(sec_ro_sin_erd - sec_erd_saved, 0.15)
        sec_erd_saved = sec_ro_sin_erd - sec_ro_con_erd
    else:
        sec_erd_saved = 0.0
        sec_ro_con_erd = sec_ro_sin_erd

    # Auxiliaries (dosing, SCADA, amortized CIP + 2nd pass Boron if needed)
    sec_aux = 0.04 + (0.14 if flags["needs_boron_polishing"] else 0.0)

    sec_tot_sin_erd = sec_pozo + sec_pretrat + sec_ro_sin_erd + sec_aux
    sec_tot_con_erd = sec_pozo + sec_pretrat + sec_ro_con_erd + sec_aux

    # Pump Power Sizing (kW, using winter pressure if seasonal enabled + safety factor)
    dp_hp_sizing = max(p_feed_sizing - 2.5, 4.0)
    hp_pump_kw = (q_feed * dp_hp_sizing / (36.0 * config.eta_hp_pump)) * pump_sf
    feed_pump_kw = (q_feed * p_pretrat_bar / (36.0 * config.eta_feed_pump)) * pump_sf
    well_pump_kw = (q_feed * (h_din * 0.0981) / (36.0 * config.eta_well_pump)) * pump_sf if h_din > 0 else 0.0

    # 9. Process Train Classification
    if water.TDS <= 1000.0 and not flags["is_scaling_critical"]:
        train_parts = [tr("train_a", lang)]
    elif water.TDS <= 3000.0:
        train_parts = [tr("train_b", lang)]
    else:
        train_parts = [tr("train_c", lang)]

    if flags["needs_dechlor"]:
        train_parts.append(tr("mod_cl2", lang))
    if flags["needs_neutralization"]:
        train_parts.append(tr("mod_neut", lang))
    if flags["needs_fe_removal"]:
        train_parts.append(tr("mod_fe_cat", lang))
    if flags["needs_as_oxidation"]:
        train_parts.append(tr("mod_as_ox", lang))
    if flags["needs_boron_polishing"]:
        train_parts.append(tr("mod_boron_2nd", lang))

    return PlantDesignResult(
        well_id=water.well_id,
        membrane=membrane,
        water=water,
        ion_balance=ion_bal,
        scaling=scaling,
        recovery_Y=round(Y, 3),
        cf=scaling.cf,
        limiting_factor_code=limiting_code,
        limiting_factor_label=tr(limiting_code, lang),
        q_permeate_m3h=round(q_perm, 2),
        q_feed_m3h=round(q_feed, 2),
        q_concentrate_m3h=round(q_conc, 2),
        mass_balance_err=mass_err,
        n_elements=arr["n_elements"],
        n_vessels=arr["n_vessels"],
        elements_per_vessel=arr["elements_per_vessel"],
        n_stages=arr["n_stages"],
        stage_array_str=arr["stage_array_str"],
        actual_flux_lmh=arr["actual_flux_lmh"],
        conc_flow_per_last_vessel_m3h=arr["conc_per_last_vessel"],
        crossflow_ok=arr["crossflow_ok"],
        tcf_design=tr_design["tcf"],
        pi_feed_bar=tr_design["pi_feed_bar"],
        pi_fc_wall_bar=tr_design["pi_fc_wall_bar"],
        ndp_bar=tr_design["ndp_bar"],
        dp_vessels_bar=tr_design["dp_vessels_bar"],
        p_feed_design_bar=tr_design["p_feed_bar"],
        p_feed_sizing_bar=round(p_feed_sizing, 2),
        hp_pump_kw=round(hp_pump_kw, 2),
        feed_pump_kw=round(feed_pump_kw, 2),
        well_pump_kw=round(well_pump_kw, 2),
        permeate_quality=perm_for_compliance,
        boron_details=boron_for_compliance,
        norm_compliance=compliance,
        seasonal_summary=seasonal_summary,
        erd_active=erd_viable,
        sec_pozo_kwh_m3=round(sec_pozo, 3),
        sec_pretrat_kwh_m3=round(sec_pretrat, 3),
        sec_ro_sin_erd_kwh_m3=round(sec_ro_sin_erd, 3),
        sec_ro_con_erd_kwh_m3=round(sec_ro_con_erd, 3),
        sec_erd_saved_kwh_m3=round(sec_erd_saved, 3),
        sec_aux_kwh_m3=round(sec_aux, 3),
        sec_total_sin_erd_kwh_m3=round(sec_tot_sin_erd, 3),
        sec_total_con_erd_kwh_m3=round(sec_tot_con_erd, 3),
        train_label=" ".join(train_parts),
        status_code=expert["status_code"],
        status_label=expert["status_label"],
        flags=flags,
        alerts=expert["alerts"],
    )
