"""
Hydronium v1.0 - Commercial BOM, AACE Class 4 CAPEX & OPEX / LCOW Module
Translates hydraulic & chemical plant design into:
- Structured Bill of Materials (BOM) scaled via Six-Tenths capacity rule
- Material & Pressure factors (PVC Sch80 / SS304 / SS316L / Duplex)
- Full AACE Class 4 CAPEX (Equipment, Freight, Piping/Skid, E&I/PLC, Civil, Eng, Contingency)
- Complete OPEX & Levelized Cost of Water (USD/m3)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .catalog import load_cost_factors
from .hydraulics_energy import PlantDesignResult
from .i18n import tr


@dataclass
class BOMItem:
    code: str
    description: str
    qty: float
    unit: str
    unit_cost_usd: float
    subtotal_usd: float


@dataclass
class EconomicsResult:
    bom_items: List[BOMItem]
    equipment_exw_usd: float
    freight_import_usd: float
    skid_piping_valves_usd: float
    electrical_plc_usd: float
    civil_installation_usd: float
    engineering_commissioning_usd: float
    direct_subtotal_usd: float
    contingency_pct: float
    contingency_usd: float
    capex_total_usd: float
    commercial_margin_pct: float
    suggested_sell_price_usd: float
    capex_per_m3d_usd: float
    # OPEX & LCOW (USD/m3 permeate)
    opex_energy_usd_m3: float
    opex_chemicals_usd_m3: float
    opex_cartridges_usd_m3: float
    opex_membranes_usd_m3: float
    opex_maintenance_usd_m3: float
    opex_total_usd_m3: float
    capex_amort_usd_m3: float
    lcow_usd_m3: float
    annual_permeate_m3: float
    annual_opex_usd: float


def _scale_cost(c_ref: float, q_target: float, q_ref: float, exponent: float) -> float:
    ratio = max(q_target, 0.05) / max(q_ref, 0.05)
    return c_ref * (ratio ** exponent)


def estimate_plant_economics(
    design: PlantDesignResult,
    cost_factors: Optional[Dict[str, Any]] = None,
    material_key: str = "PVC_Sch80_SS316L",
    electricity_usd_kwh: Optional[float] = None,
    commercial_margin_pct: Optional[float] = None,
    profile: str = "standard",
    lang: str = "es",
) -> EconomicsResult:
    """Compute BOM, AACE Class 4 CAPEX, OPEX and LCOW in USD (currency conversion handled at display)."""
    cf = cost_factors if cost_factors is not None else load_cost_factors()
    eq = cf["equipment_reference"]
    aace = cf["aace_class4_factors"]
    opx = cf["opex_defaults"]

    mat_factor = float(cf["material_factors"].get(material_key, {"factor": 1.25})["factor"])
    # High-pressure factor when operating pressure > 25 bar
    p_factor = 1.35 if design.p_feed_sizing_bar > 25.0 else (1.15 if design.p_feed_sizing_bar > 18.0 else 1.0)

    q_feed = design.q_feed_m3h
    q_perm = design.q_permeate_m3h
    flags = design.flags

    bom: List[BOMItem] = []

    def add_bom(code: str, label_key: str, qty: float, unit: str, unit_cost: float):
        u_round = round(unit_cost, 2)
        bom.append(BOMItem(code=code, description=tr(label_key, lang), qty=qty, unit=unit, unit_cost_usd=u_round, subtotal_usd=round(qty * u_round, 2)))

    # 1. Feed / Booster Pump
    c_feed_p = _scale_cost(eq["feed_pump_ref_usd"], q_feed, eq["feed_pump_ref_m3h"], eq["feed_pump_exponent"]) * (0.85 + 0.15 * mat_factor)
    add_bom("EQ-01", "bom_feed_pump", 1, "u", c_feed_p)

    # 2. Multimedia Filter
    c_mmf = _scale_cost(eq["multimedia_filter_ref_usd"], q_feed, eq["multimedia_filter_ref_m3h"], eq["multimedia_filter_exponent"])
    add_bom("EQ-02", "bom_multimedia", 1, "u", c_mmf)

    # 3. Optional Fe/Mn Catalytic Filter
    if flags.get("needs_fe_removal", False):
        c_fe = _scale_cost(eq["fe_catalytic_filter_ref_usd"], q_feed, eq["fe_catalytic_filter_ref_m3h"], eq["fe_catalytic_filter_exponent"])
        add_bom("EQ-03", "bom_fe_cat", 1, "u", c_fe)

    # 4. Optional Dechlorination / As Oxidation / Neutralization
    if flags.get("needs_dechlor", False):
        add_bom("EQ-04", "bom_dechlor", 1, "u", eq["dosing_station_usd"] * 1.25)
    if flags.get("needs_as_oxidation", False):
        add_bom("EQ-05", "bom_as_ox", 1, "u", eq["dosing_station_usd"])
    if flags.get("needs_neutralization", False):
        add_bom("EQ-06", "bom_neut", 1, "u", eq["dosing_station_usd"] * 1.4)

    # 5. Antiscalant Dosing Station
    add_bom("EQ-07", "bom_antiscalant", 1, "u", eq["dosing_station_usd"])

    # 6. 5-Micron Cartridge Filter
    c_cart = _scale_cost(eq["cartridge_filter_ref_usd"], q_feed, eq["cartridge_filter_ref_m3h"], eq["cartridge_filter_exponent"]) * (0.9 + 0.1 * mat_factor)
    add_bom("EQ-08", "bom_cartridge", 1, "u", c_cart)

    # 7. High-Pressure RO Pump + VFD
    c_hp = _scale_cost(eq["hp_pump_ref_usd"], max(design.hp_pump_kw, 0.75), eq["hp_pump_ref_kw"], eq["hp_pump_exponent"]) * mat_factor * p_factor
    add_bom("EQ-09", "bom_hp_pump", 1, "u", c_hp)

    # 8. Pressure Vessels (FRP)
    if design.membrane.size == "4040":
        v_key = f"pressure_vessel_4040_{min(3, max(1, design.elements_per_vessel))}el_usd"
        c_vessel = eq.get(v_key, eq["pressure_vessel_4040_2el_usd"]) * p_factor
    else:
        el_map = 3 if design.elements_per_vessel <= 3 else (4 if design.elements_per_vessel <= 4 else 6)
        v_key = f"pressure_vessel_8040_{el_map}el_usd"
        c_vessel = eq.get(v_key, eq["pressure_vessel_8040_6el_usd"]) * p_factor
    add_bom("EQ-10", "bom_vessels", design.n_vessels, "u", c_vessel)

    # 9. RO Membrane Elements
    add_bom("EQ-11", "bom_membranes", design.n_elements, "u", design.membrane.unit_price_usd)

    # 10. Optional ERD Turbocharger
    if design.erd_active:
        c_erd = _scale_cost(eq["erd_turbocharger_ref_usd"], design.q_concentrate_m3h, eq["erd_turbocharger_ref_m3h"], eq["erd_turbocharger_exponent"]) * mat_factor
        add_bom("EQ-12", "bom_erd", 1, "u", c_erd)

    # 11. Optional 2nd Pass Boron Polishing
    ro_core_usd = c_hp + design.n_vessels * c_vessel + design.n_elements * design.membrane.unit_price_usd
    if flags.get("needs_boron_polishing", False):
        c_boron = ro_core_usd * eq["boron_2nd_pass_factor_of_ro"]
        add_bom("EQ-13", "bom_boron", 1, "u", c_boron)

    # 12. CIP Cleaning Skid
    c_cip = _scale_cost(eq["cip_skid_ref_usd"], q_feed, eq["cip_skid_ref_m3h"], eq["cip_skid_exponent"])
    add_bom("EQ-14", "bom_cip", 1, "u", c_cip)

    # 13. Post-Treatment / Remineralization
    c_remin = _scale_cost(eq["remin_calcite_ref_usd"], q_perm, eq["remin_calcite_ref_m3h"], eq["remin_calcite_exponent"])
    add_bom("EQ-15", "bom_remin", 1, "u", c_remin)

    equipment_exw = sum(item.subtotal_usd for item in bom)

    # AACE Class 4 Factorized Indirects & Installation
    freight = equipment_exw * aace["freight_import_pct"]
    eq_landed = equipment_exw + freight
    skid_piping = eq_landed * aace["skid_piping_valves_pct"] * (0.85 + 0.15 * mat_factor)
    electrical_plc = eq_landed * aace["electrical_plc_inst_pct"]
    civil_inst = eq_landed * aace["civil_installation_pct"]
    eng_comm = eq_landed * aace["engineering_commissioning_pct"]

    direct_subtotal = eq_landed + skid_piping + electrical_plc + civil_inst + eng_comm
    cont_pct = aace["contingency_conservative_pct"] if profile == "conservative" else aace["contingency_standard_pct"]
    contingency = direct_subtotal * cont_pct
    capex_total = direct_subtotal + contingency

    margin_pct = float(commercial_margin_pct) if commercial_margin_pct is not None else float(aace["commercial_margin_pct"])
    sell_price = capex_total * (1.0 + margin_pct)
    capex_per_m3d = capex_total / max(q_perm * 24.0, 1.0)

    # OPEX & Levelized Cost of Water (LCOW, USD/m3 permeate)
    elec_rate = float(electricity_usd_kwh) if electricity_usd_kwh is not None else float(opx["electricity_usd_kwh"])
    opex_energy = design.sec_total_con_erd_kwh_m3 * elec_rate

    # Chemicals: antiscalant + optional SBS/NaOH/Acid + CIP
    as_kg_m3_perm = (opx["antiscalant_dose_mgL"] / 1000.0) / design.recovery_Y
    chem_cost = as_kg_m3_perm * opx["antiscalant_usd_kg"] + opx["cip_chemical_usd_per_m3"]
    if flags.get("needs_dechlor", False):
        sbs_kg = (max(design.water.Cl2, 0.5) * 3.0 / 1000.0) / design.recovery_Y
        chem_cost += sbs_kg * opx["sbs_usd_kg"]
    if flags.get("needs_boron_polishing", False) or flags.get("needs_neutralization", False):
        chem_cost += 0.025 * opx["naoh_usd_kg"]

    opex_cart = float(opx["cartridge_usd_per_m3"])
    annual_m3 = q_perm * float(opx["operating_hours_yr"])
    mem_total_cost = design.n_elements * design.membrane.unit_price_usd * (1.0 + aace["freight_import_pct"])
    opex_mem = mem_total_cost / max(annual_m3 * float(opx["membrane_life_years"]), 1.0)
    opex_maint = (capex_total * float(opx["maintenance_pct_capex_yr"])) / max(annual_m3, 1.0)

    opex_total = opex_energy + chem_cost + opex_cart + opex_mem + opex_maint

    # CAPEX Amortization via Capital Recovery Factor (CRF)
    r = float(opx["capex_interest_rate"])
    n_yr = int(opx["capex_amort_years"])
    crf = (r * ((1.0 + r) ** n_yr)) / (((1.0 + r) ** n_yr) - 1.0)
    capex_amort_m3 = (capex_total * crf) / max(annual_m3, 1.0)
    lcow = opex_total + capex_amort_m3

    return EconomicsResult(
        bom_items=bom,
        equipment_exw_usd=round(equipment_exw, 2),
        freight_import_usd=round(freight, 2),
        skid_piping_valves_usd=round(skid_piping, 2),
        electrical_plc_usd=round(electrical_plc, 2),
        civil_installation_usd=round(civil_inst, 2),
        engineering_commissioning_usd=round(eng_comm, 2),
        direct_subtotal_usd=round(direct_subtotal, 2),
        contingency_pct=cont_pct,
        contingency_usd=round(contingency, 2),
        capex_total_usd=round(capex_total, 2),
        commercial_margin_pct=margin_pct,
        suggested_sell_price_usd=round(sell_price, 2),
        capex_per_m3d_usd=round(capex_per_m3d, 1),
        opex_energy_usd_m3=round(opex_energy, 4),
        opex_chemicals_usd_m3=round(chem_cost, 4),
        opex_cartridges_usd_m3=round(opex_cart, 4),
        opex_membranes_usd_m3=round(opex_mem, 4),
        opex_maintenance_usd_m3=round(opex_maint, 4),
        opex_total_usd_m3=round(opex_total, 4),
        capex_amort_usd_m3=round(capex_amort_m3, 4),
        lcow_usd_m3=round(lcow, 4),
        annual_permeate_m3=round(annual_m3, 1),
        annual_opex_usd=round(opex_total * annual_m3, 2),
    )
