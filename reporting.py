"""
Hydronium v1.0 - Auditable Excel & White-Label PDF Reporting Module
Generates:
- Multi-sheet stylized Excel workbook (.xlsx) for single-well design
- Multi-well screening & geodetic rescue Excel workbook (.xlsx)
- White-Label Technical Sheet & Commercial Proposal PDF (.pdf) via ReportLab
"""
from __future__ import annotations

import datetime
import io
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .catalog import (
    flow_from_m3h,
    flow_unit_label,
    flux_from_lmh,
    flux_unit_label,
    format_currency,
    load_cost_factors,
    pressure_from_bar,
    pressure_unit_label,
    temp_from_c,
    temp_unit_label,
)
from .economics import EconomicsResult
from .hydraulics_energy import PlantDesignResult
from .i18n import tr


# ---------------------------------------------------------
# Styling Helpers (OpenPyXL)
# ---------------------------------------------------------
NAVY = "1B365D"
SLATE = "2C5282"
LIGHT_BG = "F2F6FA"
WHITE = "FFFFFF"
BORDER_GRAY = "CBD5E0"
GREEN_BG = "D4EDDA"
GREEN_FG = "155724"
AMBER_BG = "FFF3CD"
AMBER_FG = "856404"
RED_BG = "F8D7DA"
RED_FG = "721C24"

THIN_SIDE = Side(style="thin", color=BORDER_GRAY)
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def _style_title_banner(ws, title: str, subtitle: str, ncols: int = 6):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    c1 = ws.cell(row=1, column=1, value=title)
    c1.font = Font(name="Calibri", size=14, bold=True, color=WHITE)
    c1.fill = PatternFill("solid", fgColor=NAVY)
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    c2 = ws.cell(row=2, column=1, value=subtitle)
    c2.font = Font(name="Calibri", size=10, italic=True, color="E2E8F0")
    c2.fill = PatternFill("solid", fgColor=SLATE)
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20


def _style_section_header(ws, row: int, text: str, ncols: int = 6):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(name="Calibri", size=11, bold=True, color=NAVY)
    c.fill = PatternFill("solid", fgColor="DCE6F1")
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[row].height = 22


def _style_table_headers(ws, row: int, headers: List[str]):
    for idx, h in enumerate(headers, start=1):
        c = ws.cell(row=row, column=idx, value=h)
        c.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = CELL_BORDER
    ws.row_dimensions[row].height = 22


def _apply_row_style(ws, row: int, ncols: int, zebra: bool = False, bold: bool = False):
    fill = PatternFill("solid", fgColor=LIGHT_BG if zebra else WHITE)
    for col in range(1, ncols + 1):
        c = ws.cell(row=row, column=col)
        c.font = Font(name="Calibri", size=10, bold=bold, color="1A202C")
        if c.fill is None or c.fill.fill_type is None:
            c.fill = fill
        c.border = CELL_BORDER
        if isinstance(c.value, (int, float)):
            c.alignment = Alignment(horizontal="right", vertical="center")
        else:
            c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _autofit_columns(ws, min_width: int = 12, max_width: int = 44):
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            if cell.row in (1, 2):
                continue
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))


def _status_colors(code: str) -> Tuple[str, str]:
    c = (code or "").upper()
    if c == "GREEN":
        return GREEN_BG, GREEN_FG
    if c == "AMBER":
        return AMBER_BG, AMBER_FG
    return RED_BG, RED_FG


# ---------------------------------------------------------
# 1. Single-Well Auditable Excel Workbook
# ---------------------------------------------------------
def export_design_to_excel(
    design: PlantDesignResult,
    econ: EconomicsResult,
    cost_factors: Optional[Dict[str, Any]] = None,
    currency_code: str = "USD",
    unit_system: str = "metric",
    lang: str = "es",
    company_name: str = "Hydronium",
    client_name: str = "Proyecto BWRO",
) -> bytes:
    """Create a 4-sheet auditable Excel workbook (.xlsx) and return raw bytes."""
    cf = cost_factors if cost_factors is not None else load_cost_factors()
    curr = cf.get("currencies", {}).get(currency_code, {"symbol": "$", "rate_from_usd": 1.0})
    rate = float(curr["rate_from_usd"])
    sym = curr["symbol"]
    is_es = lang == "es"

    fu = flow_unit_label(unit_system)
    pu = pressure_unit_label(unit_system)
    tu = temp_unit_label(unit_system)
    flu = flux_unit_label(unit_system)
    date_str = datetime.date.today().isoformat()

    wb = Workbook()

    # ========== SHEET 1: Resumen Ejecutivo ==========
    ws1 = wb.active
    ws1.title = "Resumen_Ejecutivo" if is_es else "Executive_Summary"
    ws1.views.sheetView[0].showGridLines = True

    _style_title_banner(
        ws1,
        f"{company_name} — {'Memoria de Cálculo RO' if is_es else 'RO Conceptual Engineering Workbook'}",
        f"{'Proyecto' if is_es else 'Project'}: {client_name} | {'Pozo' if is_es else 'Well'}: {design.well_id} | {date_str}",
        ncols=5,
    )

    _style_section_header(ws1, 4, tr("pdf_sec_summary", lang), ncols=5)
    _style_table_headers(
        ws1,
        5,
        ["Categoría", "Indicador", "Valor", "Unidad", "Observación"]
        if is_es
        else ["Category", "Metric", "Value", "Unit", "Notes"],
    )

    summary_rows = [
        ("Proceso" if is_es else "Process", "Estado Semáforo" if is_es else "Traffic-Light Status", design.status_label, "-", design.train_label),
        ("Hidráulica" if is_es else "Hydraulics", tr("kpi_recovery", lang), round(design.recovery_Y * 100.0, 1), "%", f"{tr('kpi_limiting', lang)}: {design.limiting_factor_label}"),
        ("Hidráulica" if is_es else "Hydraulics", tr("kpi_feed_flow", lang), round(flow_from_m3h(design.q_feed_m3h, unit_system), 2), fu, f"CF = {design.cf:.2f}x"),
        ("Hidráulica" if is_es else "Hydraulics", tr("flow_target_label", lang), round(flow_from_m3h(design.q_permeate_m3h, unit_system), 2), fu, f"Err masa = {design.mass_balance_err:.2e}"),
        ("Hidráulica" if is_es else "Hydraulics", tr("kpi_reject_flow", lang), round(flow_from_m3h(design.q_concentrate_m3h, unit_system), 2), fu, f"Crossflow OK: {design.crossflow_ok}"),
        ("Membranas" if is_es else "Membranes", tr("membrane_select_label", lang), design.membrane.display_name, "-", design.stage_array_str),
        ("Membranas" if is_es else "Membranes", tr("kpi_elements", lang), f"{design.n_elements} / {design.n_vessels}", "el / PV", f"Flux = {flux_from_lmh(design.actual_flux_lmh, unit_system):.1f} {flu}"),
        ("Presión" if is_es else "Pressure", tr("kpi_feed_pressure", lang), round(pressure_from_bar(design.p_feed_design_bar, unit_system), 2), pu, f"Bomba (T_min): {pressure_from_bar(design.p_feed_sizing_bar, unit_system):.1f} {pu}"),
        ("Energía" if is_es else "Energy", tr("kpi_sec_total", lang), design.sec_total_con_erd_kwh_m3, "kWh/m³", f"Sin ERD: {design.sec_total_sin_erd_kwh_m3:.3f} | ERD activo: {design.erd_active}"),
        ("Calidad" if is_es else "Quality", tr("kpi_permeate_tds", lang), design.permeate_quality["TDS"], "mg/L", f"Cruda: {design.water.TDS:.1f} mg/L"),
        ("Calidad" if is_es else "Quality", tr("kpi_permeate_boron", lang), design.permeate_quality["B"], "mg/L", f"Rechazo B: {design.boron_details['boron_rejection_pct']}%"),
        ("Economía" if is_es else "Economics", tr("kpi_capex", lang), round(econ.capex_total_usd * rate, 2), currency_code, f"{format_currency(econ.capex_per_m3d_usd, currency_code, cf, 0)} / (m³/d)"),
        ("Economía" if is_es else "Economics", tr("kpi_sell_price", lang), round(econ.suggested_sell_price_usd * rate, 2), currency_code, f"Margen: {econ.commercial_margin_pct*100:.0f}%"),
        ("Economía" if is_es else "Economics", tr("kpi_opex_m3", lang), round(econ.opex_total_usd_m3 * rate, 4), f"{currency_code}/m³", f"Anual: {format_currency(econ.annual_opex_usd, currency_code, cf, 0)}"),
        ("Economía" if is_es else "Economics", tr("kpi_lcow", lang), round(econ.lcow_usd_m3 * rate, 4), f"{currency_code}/m³", f"OPEX + Amort. CAPEX (CRF)"),
    ]

    for idx, rdata in enumerate(summary_rows, start=6):
        for cidx, val in enumerate(rdata, start=1):
            ws1.cell(row=idx, column=cidx, value=val)
        _apply_row_style(ws1, idx, 5, zebra=(idx % 2 == 1), bold=(idx in (6, 17, 20)))
        if idx == 6:
            bg, fg = _status_colors(design.status_code)
            ws1.cell(row=idx, column=3).fill = PatternFill("solid", fgColor=bg)
            ws1.cell(row=idx, column=3).font = Font(name="Calibri", size=10, bold=True, color=fg)
        if idx in (17, 18):
            ws1.cell(row=idx, column=3).number_format = f'"{sym} "#,##0.00'
        elif idx in (19, 20):
            ws1.cell(row=idx, column=3).number_format = f'"{sym} "#,##0.0000'

    # Seasonal section if enabled
    next_r = 22
    if design.seasonal_summary:
        s = design.seasonal_summary
        _style_section_header(ws1, next_r, "Verificación Estacional (Invierno vs. Verano)" if is_es else "Seasonal Verification (Winter vs. Summer)", ncols=5)
        _style_table_headers(ws1, next_r + 1, ["Escenario", f"Temperatura ({tu})", f"Presión ({pu})", "TDS Permeado (mg/L)", "Boro Permeado (mg/L)"] if is_es else ["Scenario", f"Temperature ({tu})", f"Pressure ({pu})", "Permeate TDS (mg/L)", "Permeate Boron (mg/L)"])
        s_rows = [
            ("Invierno (T mín)" if is_es else "Winter (T min)", round(temp_from_c(s["temp_min_c"], unit_system), 1), round(pressure_from_bar(s["p_feed_winter_bar"], unit_system), 2), s["tds_perm_winter_mgL"], s["boron_perm_winter_mgL"]),
            ("Verano (T máx)" if is_es else "Summer (T max)", round(temp_from_c(s["temp_max_c"], unit_system), 1), round(pressure_from_bar(s["p_feed_summer_bar"], unit_system), 2), s["tds_perm_summer_mgL"], s["boron_perm_summer_mgL"]),
        ]
        for i, sr in enumerate(s_rows, start=next_r + 2):
            for cidx, val in enumerate(sr, start=1):
                ws1.cell(row=i, column=cidx, value=val)
            _apply_row_style(ws1, i, 5, zebra=(i % 2 == 1))
        next_r += 5

    # Disclaimer footer
    ws1.merge_cells(start_row=next_r, start_column=1, end_row=next_r, end_column=5)
    disc_cell = ws1.cell(row=next_r, column=1, value=tr("pdf_disclaimer", lang))
    disc_cell.font = Font(name="Calibri", size=9, italic=True, color="4A5568")
    disc_cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws1.row_dimensions[next_r].height = 32
    _autofit_columns(ws1)

    # ========== SHEET 2: Balance Hidráulico-Químico ==========
    ws2 = wb.create_sheet("Balance_Hidraulico_Quimico" if is_es else "Hydraulic_Chemical_Balance")
    _style_title_banner(
        ws2,
        "Balance Hidráulico, Química Davies y Energía (SEC)" if is_es else "Hydraulic Balance, Davies Chemistry & Energy (SEC)",
        f"{design.well_id} | {design.membrane.display_name} | Y = {design.recovery_Y*100:.1f}%",
        ncols=5,
    )

    # 2A Water quality raw vs permeate
    _style_section_header(ws2, 4, "A. Calidad de Agua Cruda vs. Permeado" if is_es else "A. Raw Water vs. Permeate Quality", ncols=5)
    _style_table_headers(ws2, 5, ["Parámetro", "Agua Cruda", "Permeado", "Rechazo Estimado", "Unidad"] if is_es else ["Parameter", "Raw Feed", "Permeate", "Est. Reject", "Unit"])

    w = design.water
    pq = design.permeate_quality
    cf_val = design.cf
    wq_rows = [
        ("pH", w.pH, pq["pH"], design.scaling.pH_conc, "u. pH"),
        ("Temperatura" if is_es else "Temperature", round(temp_from_c(w.Temp_C, unit_system), 1), round(temp_from_c(w.Temp_C, unit_system), 1), round(temp_from_c(w.Temp_C, unit_system), 1), tu),
        ("TDS", round(w.TDS, 1), pq["TDS"], round(w.TDS * cf_val, 1), "mg/L"),
        ("Ca", round(w.Ca, 2), round(w.Ca * 0.01, 2), round(w.Ca * cf_val, 1), "mg/L"),
        ("Mg", round(w.Mg, 2), round(w.Mg * 0.01, 2), round(w.Mg * cf_val, 1), "mg/L"),
        ("Na", round(w.Na, 2), pq["Na"], round(w.Na * cf_val, 1), "mg/L"),
        ("Cl", round(w.Cl, 2), pq["Cl"], round(w.Cl * cf_val, 1), "mg/L"),
        ("SO4", round(w.SO4, 2), pq["SO4"], round(w.SO4 * cf_val, 1), "mg/L"),
        ("HCO3", round(w.HCO3, 2), round(w.HCO3 * 0.04, 2), round(w.HCO3 * cf_val, 1), "mg/L"),
        ("NO3", round(w.NO3, 2), pq["NO3"], round(w.NO3 * cf_val, 1), "mg/L"),
        ("SiO2", round(w.SiO2, 2), round(w.SiO2 * 0.02, 2), design.scaling.SiO2_conc_mgL, "mg/L"),
        ("B (Boro/Boron)", round(w.B, 3), pq["B"], round(w.B * cf_val, 2), "mg/L"),
        ("As", round(w.As, 4), pq["As"], round(w.As * cf_val, 4), "mg/L"),
        ("Fe", round(w.Fe, 4), pq["Fe"], round(w.Fe * cf_val, 4), "mg/L"),
        ("Sr", round(w.Sr, 3), round(w.Sr * 0.01, 3), round(w.Sr * cf_val, 2), "mg/L"),
        ("Ba", round(w.Ba, 4), round(w.Ba * 0.01, 4), round(w.Ba * cf_val, 3), "mg/L"),
    ]
    for idx, row_vals in enumerate(wq_rows, start=6):
        for cidx, val in enumerate(row_vals, start=1):
            ws2.cell(row=idx, column=cidx, value=val)
        _apply_row_style(ws2, idx, 5, zebra=(idx % 2 == 1))

    # 2B Davies Scaling & Ion Balance
    r_sc = 6 + len(wq_rows) + 1
    _style_section_header(ws2, r_sc, "B. Índices de Incrustación (Modelo Davies) y Electroneutralidad" if is_es else "B. Scaling Indices (Davies Model) & Electroneutrality", ncols=5)
    _style_table_headers(ws2, r_sc + 1, ["Índice / Parámetro", "Valor", "Límite c/Antiincrustante", "Unidad", "Estado"] if is_es else ["Index / Parameter", "Value", "Limit (w/ Antiscalant)", "Unit", "Status"])
    sc = design.scaling
    ib = design.ion_balance
    sc_rows = [
        ("Balance Iónico (CBE)" if is_es else "Ion Balance (CBE)", ib.cbe_pct, "+/- 5.0 (warn 10)", "%", ib.status),
        ("Fuerza Iónica Rechazo (I)" if is_es else "Concentrate Ionic Strength (I)", sc.ionic_strength, "-", "mol/L", "Info"),
        ("Saturación CaSO4 (Yeso)" if is_es else "CaSO4 Saturation (Gypsum)", sc.CaSO4_sat_pct, 230.0, "%", "OK" if sc.CaSO4_sat_pct <= 230 else "EXCEDE"),
        ("Saturación SrSO4 (Celestina)" if is_es else "SrSO4 Saturation (Celestite)", sc.SrSO4_sat_pct, 800.0, "%", "OK" if sc.SrSO4_sat_pct <= 800 else "EXCEDE"),
        ("Saturación BaSO4 (Barita)" if is_es else "BaSO4 Saturation (Barite)", sc.BaSO4_sat_pct, 6000.0, "%", "OK" if sc.BaSO4_sat_pct <= 6000 else "EXCEDE"),
        ("Sílice Rechazo (SiO2)" if is_es else "Concentrate Silica (SiO2)", sc.SiO2_conc_mgL, 220.0, "mg/L", "OK" if sc.SiO2_conc_mgL <= 220 else "EXCEDE"),
        ("LSI Rechazo (ASTM D3739)" if is_es else "Concentrate LSI (ASTM D3739)", sc.LSI_conc, 2.5, "-", "OK" if sc.LSI_conc <= 2.5 else "EXCEDE"),
    ]
    for offset, row_vals in enumerate(sc_rows):
        rr = r_sc + 2 + offset
        for cidx, val in enumerate(row_vals, start=1):
            ws2.cell(row=rr, column=cidx, value=val)
        _apply_row_style(ws2, rr, 5, zebra=(rr % 2 == 1))

    # 2C Energy SEC Breakdown + BarChart
    r_en = r_sc + 2 + len(sc_rows) + 1
    _style_section_header(ws2, r_en, "C. Desglose Energético Completo (SEC en kWh/m³ permeado)" if is_es else "C. Full Energy Breakdown (SEC in kWh/m³ permeate)", ncols=5)
    _style_table_headers(ws2, r_en + 1, ["Etapa Energética", "SEC Sin ERD", "SEC Con ERD", "Unidad", "Potencia Bomba (kW)"] if is_es else ["Energy Stage", "SEC w/o ERD", "SEC w/ ERD", "Unit", "Pump Power (kW)"])
    en_rows = [
        ("Bombeo de Pozo" if is_es else "Well Pumping", design.sec_pozo_kwh_m3, design.sec_pozo_kwh_m3, "kWh/m³", design.well_pump_kw),
        ("Pretratamiento" if is_es else "Pretreatment", design.sec_pretrat_kwh_m3, design.sec_pretrat_kwh_m3, "kWh/m³", design.feed_pump_kw),
        ("Ósmosis Inversa (RO)" if is_es else "Reverse Osmosis (RO)", design.sec_ro_sin_erd_kwh_m3, design.sec_ro_con_erd_kwh_m3, "kWh/m³", design.hp_pump_kw),
        ("Auxiliares / CIP / 2.º Paso" if is_es else "Auxiliaries / CIP / 2nd Pass", design.sec_aux_kwh_m3, design.sec_aux_kwh_m3, "kWh/m³", "-"),
    ]
    en_start = r_en + 2
    for offset, row_vals in enumerate(en_rows):
        rr = en_start + offset
        for cidx, val in enumerate(row_vals, start=1):
            ws2.cell(row=rr, column=cidx, value=val)
        _apply_row_style(ws2, rr, 5, zebra=(rr % 2 == 1))
    en_tot_row = en_start + len(en_rows)
    ws2.cell(row=en_tot_row, column=1, value="TOTAL SEC")
    ws2.cell(row=en_tot_row, column=2, value=f"=SUM(B{en_start}:B{en_tot_row-1})")
    ws2.cell(row=en_tot_row, column=3, value=f"=SUM(C{en_start}:C{en_tot_row-1})")
    ws2.cell(row=en_tot_row, column=4, value="kWh/m³")
    ws2.cell(row=en_tot_row, column=5, value=round(design.well_pump_kw + design.feed_pump_kw + design.hp_pump_kw, 2))
    _apply_row_style(ws2, en_tot_row, 5, zebra=False, bold=True)
    for col in (2, 3):
        ws2.cell(row=en_tot_row, column=col).number_format = "0.000"

    chart = BarChart()
    chart.type = "col"
    chart.style = 10
    chart.title = "SEC Breakdown (kWh/m³)"
    chart.y_axis.title = "kWh/m³"
    data_ref = Reference(ws2, min_col=2, max_col=3, min_row=r_en + 1, max_row=en_tot_row - 1)
    cats_ref = Reference(ws2, min_col=1, min_row=en_start, max_row=en_tot_row - 1)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.height = 9
    chart.width = 14
    ws2.add_chart(chart, f"G{r_en}")
    _autofit_columns(ws2)

    # ========== SHEET 3: BOM, CAPEX y OPEX ==========
    ws3 = wb.create_sheet("BOM_CAPEX_OPEX")
    _style_title_banner(
        ws3,
        f"Lista de Materiales (BOM), CAPEX AACE Clase 4 y OPEX ({currency_code})"
        if is_es
        else f"Bill of Materials (BOM), AACE Class 4 CAPEX & OPEX ({currency_code})",
        f"{client_name} | {design.well_id} | {'Tipo de cambio' if is_es else 'FX Rate'}: 1 USD = {rate} {currency_code}",
        ncols=6,
    )

    _style_section_header(ws3, 4, "A. Lista de Equipos Principales (BOM EXW)" if is_es else "A. Major Equipment List (BOM EXW)", ncols=6)
    _style_table_headers(ws3, 5, ["Código", "Descripción", "Cantidad", "Unidad", f"Costo Unit. ({currency_code})", f"Subtotal ({currency_code})"] if is_es else ["Code", "Description", "Qty", "Unit", f"Unit Cost ({currency_code})", f"Subtotal ({currency_code})"])

    bom_start = 6
    for idx, item in enumerate(econ.bom_items):
        rr = bom_start + idx
        ws3.cell(row=rr, column=1, value=item.code)
        ws3.cell(row=rr, column=2, value=item.description)
        ws3.cell(row=rr, column=3, value=item.qty)
        ws3.cell(row=rr, column=4, value=item.unit)
        ws3.cell(row=rr, column=5, value=round(item.unit_cost_usd * rate, 2))
        ws3.cell(row=rr, column=6, value=f"=C{rr}*E{rr}")
        _apply_row_style(ws3, rr, 6, zebra=(rr % 2 == 1))
        ws3.cell(row=rr, column=5).number_format = f'"{sym} "#,##0.00'
        ws3.cell(row=rr, column=6).number_format = f'"{sym} "#,##0.00'

    bom_tot = bom_start + len(econ.bom_items)
    ws3.cell(row=bom_tot, column=1, value="EXW")
    ws3.cell(row=bom_tot, column=2, value="Subtotal Equipos Principales (EXW)" if is_es else "Major Equipment Subtotal (EXW)")
    ws3.cell(row=bom_tot, column=6, value=f"=SUM(F{bom_start}:F{bom_tot-1})")
    _apply_row_style(ws3, bom_tot, 6, bold=True)
    ws3.cell(row=bom_tot, column=6).number_format = f'"{sym} "#,##0.00'

    # CAPEX summary
    r_cap = bom_tot + 2
    _style_section_header(ws3, r_cap, "B. Estructura CAPEX AACE Clase 4 y Precio Comercial" if is_es else "B. AACE Class 4 CAPEX Structure & Commercial Price", ncols=6)
    _style_table_headers(ws3, r_cap + 1, ["Partida CAPEX", "Detalle", "", "", "% / Base", f"Monto ({currency_code})"] if is_es else ["CAPEX Line", "Details", "", "", "% / Basis", f"Amount ({currency_code})"])

    cap_rows = [
        ("Equipos Principales (EXW)" if is_es else "Major Equipment (EXW)", "BOM", "", "", "Base", round(econ.equipment_exw_usd * rate, 2)),
        ("Flete e Importación" if is_es else "Freight & Import", "AACE Cl. 4", "", "", "15%", round(econ.freight_import_usd * rate, 2)),
        ("Skid, Tuberías y Válvulas" if is_es else "Skid, Piping & Valves", "Material factor", "", "", "28%+", round(econ.skid_piping_valves_usd * rate, 2)),
        ("Eléctrico, Instrumentación y PLC" if is_es else "Electrical, I&C & PLC", "Tablero + SCADA", "", "", "18%", round(econ.electrical_plc_usd * rate, 2)),
        ("Obra Civil y Montaje" if is_es else "Civil & Installation", "Losa y montaje", "", "", "12%", round(econ.civil_installation_usd * rate, 2)),
        ("Ingeniería y Puesta en Marcha" if is_es else "Engineering & Commissioning", "Arranque", "", "", "10%", round(econ.engineering_commissioning_usd * rate, 2)),
        ("Contingencia AACE Clase 4" if is_es else "AACE Class 4 Contingency", "Riesgo conceptual", "", "", f"{econ.contingency_pct*100:.0f}%", round(econ.contingency_usd * rate, 2)),
    ]
    cap_start = r_cap + 2
    for idx, cr in enumerate(cap_rows):
        rr = cap_start + idx
        for cidx, val in enumerate(cr, start=1):
            ws3.cell(row=rr, column=cidx, value=val)
        _apply_row_style(ws3, rr, 6, zebra=(rr % 2 == 1))
        ws3.cell(row=rr, column=6).number_format = f'"{sym} "#,##0.00'

    r_cap_tot = cap_start + len(cap_rows)
    ws3.cell(row=r_cap_tot, column=1, value="TOTAL CAPEX ESTIMADO (AACE CLASE 4)" if is_es else "TOTAL ESTIMATED CAPEX (AACE CLASS 4)")
    ws3.cell(row=r_cap_tot, column=6, value=f"=SUM(F{cap_start}:F{r_cap_tot-1})")
    _apply_row_style(ws3, r_cap_tot, 6, bold=True)
    ws3.cell(row=r_cap_tot, column=6).number_format = f'"{sym} "#,##0.00'

    r_sell = r_cap_tot + 1
    ws3.cell(row=r_sell, column=1, value="PRECIO DE VENTA SUGERIDO (c/Margen)" if is_es else "SUGGESTED SELLING PRICE (w/ Margin)")
    ws3.cell(row=r_sell, column=5, value=f"+{econ.commercial_margin_pct*100:.0f}%")
    ws3.cell(row=r_sell, column=6, value=round(econ.suggested_sell_price_usd * rate, 2))
    _apply_row_style(ws3, r_sell, 6, bold=True)
    ws3.cell(row=r_sell, column=6).number_format = f'"{sym} "#,##0.00'

    # OPEX & LCOW
    r_op = r_sell + 2
    _style_section_header(ws3, r_op, f"C. Desglose OPEX y Costo Nivelado del Agua - LCOW ({currency_code}/m³)" if is_es else f"C. OPEX Breakdown & Levelized Cost of Water - LCOW ({currency_code}/m³)", ncols=6)
    _style_table_headers(ws3, r_op + 1, ["Concepto OPEX / LCOW", "Base de Cálculo", "", "", f"Costo ({currency_code}/m³)", f"Anual ({currency_code}/año)"] if is_es else ["OPEX / LCOW Component", "Basis", "", "", f"Cost ({currency_code}/m³)", f"Annual ({currency_code}/yr)"])
    op_rows = [
        ("Energía Eléctrica (SEC c/ERD)" if is_es else "Electricity (SEC w/ ERD)", f"{design.sec_total_con_erd_kwh_m3:.3f} kWh/m³", "", "", round(econ.opex_energy_usd_m3 * rate, 4), round(econ.opex_energy_usd_m3 * econ.annual_permeate_m3 * rate, 2)),
        ("Químicos (Antiincrustante/CIP/pH)" if is_es else "Chemicals (Antiscalant/CIP/pH)", "Dosificación", "", "", round(econ.opex_chemicals_usd_m3 * rate, 4), round(econ.opex_chemicals_usd_m3 * econ.annual_permeate_m3 * rate, 2)),
        ("Cartuchos de Seguridad 5 µm" if is_es else "5 µm Safety Cartridges", "Recambio", "", "", round(econ.opex_cartridges_usd_m3 * rate, 4), round(econ.opex_cartridges_usd_m3 * econ.annual_permeate_m3 * rate, 2)),
        ("Reposición de Membranas" if is_es else "Membrane Replacement", "Vida útil 3.5 años", "", "", round(econ.opex_membranes_usd_m3 * rate, 4), round(econ.opex_membranes_usd_m3 * econ.annual_permeate_m3 * rate, 2)),
        ("Mantenimiento y Repuestos" if is_es else "Maintenance & Spares", "3% CAPEX/año", "", "", round(econ.opex_maintenance_usd_m3 * rate, 4), round(econ.opex_maintenance_usd_m3 * econ.annual_permeate_m3 * rate, 2)),
    ]
    op_start = r_op + 2
    for idx, opr in enumerate(op_rows):
        rr = op_start + idx
        for cidx, val in enumerate(opr, start=1):
            ws3.cell(row=rr, column=cidx, value=val)
        _apply_row_style(ws3, rr, 6, zebra=(rr % 2 == 1))
        ws3.cell(row=rr, column=5).number_format = f'"{sym} "#,##0.0000'
        ws3.cell(row=rr, column=6).number_format = f'"{sym} "#,##0.00'

    r_op_tot = op_start + len(op_rows)
    ws3.cell(row=r_op_tot, column=1, value="TOTAL OPEX OPERATIVO" if is_es else "TOTAL OPERATING OPEX")
    ws3.cell(row=r_op_tot, column=5, value=f"=SUM(E{op_start}:E{r_op_tot-1})")
    ws3.cell(row=r_op_tot, column=6, value=f"=SUM(F{op_start}:F{r_op_tot-1})")
    _apply_row_style(ws3, r_op_tot, 6, bold=True)
    ws3.cell(row=r_op_tot, column=5).number_format = f'"{sym} "#,##0.0000'
    ws3.cell(row=r_op_tot, column=6).number_format = f'"{sym} "#,##0.00'

    r_amort = r_op_tot + 1
    ws3.cell(row=r_amort, column=1, value="Amortización CAPEX (CRF 8%, 10 años)" if is_es else "CAPEX Amortization (CRF 8%, 10 yrs)")
    ws3.cell(row=r_amort, column=5, value=round(econ.capex_amort_usd_m3 * rate, 4))
    ws3.cell(row=r_amort, column=6, value=round(econ.capex_amort_usd_m3 * econ.annual_permeate_m3 * rate, 2))
    _apply_row_style(ws3, r_amort, 6, zebra=True)
    ws3.cell(row=r_amort, column=5).number_format = f'"{sym} "#,##0.0000'
    ws3.cell(row=r_amort, column=6).number_format = f'"{sym} "#,##0.00'

    r_lcow = r_amort + 1
    ws3.cell(row=r_lcow, column=1, value="COSTO NIVELADO DEL AGUA (LCOW)" if is_es else "LEVELIZED COST OF WATER (LCOW)")
    ws3.cell(row=r_lcow, column=5, value=f"=E{r_op_tot}+E{r_amort}")
    ws3.cell(row=r_lcow, column=6, value=f"=F{r_op_tot}+F{r_amort}")
    _apply_row_style(ws3, r_lcow, 6, bold=True)
    ws3.cell(row=r_lcow, column=5).number_format = f'"{sym} "#,##0.0000'
    ws3.cell(row=r_lcow, column=6).number_format = f'"{sym} "#,##0.00'
    _autofit_columns(ws3)

    # ========== SHEET 4: Auditoría Normativa ==========
    ws4 = wb.create_sheet("Auditoria_Normativa" if is_es else "Regulatory_Audit")
    norm_name = design.norm_compliance["norm_name_es" if is_es else "norm_name_en"]
    _style_title_banner(
        ws4,
        "Auditoría Normativa del Permeado y Alertas de Proceso" if is_es else "Permeate Regulatory Audit & Expert Process Alerts",
        f"{norm_name} | {'Cumple Todo' if is_es else 'All Pass'}: {'SÍ' if design.norm_compliance['all_pass'] else 'NO'}",
        ncols=4,
    )

    _style_section_header(ws4, 4, "A. Cumplimiento por Parámetro" if is_es else "A. Parameter-by-Parameter Compliance", ncols=4)
    _style_table_headers(ws4, 5, ["Parámetro", "Permeado Calculado", "Límite Norma", "Resultado"] if is_es else ["Parameter", "Calculated Permeate", "Norm Limit", "Result"])

    checks = design.norm_compliance.get("checks", [])
    for idx, ch in enumerate(checks, start=6):
        ws4.cell(row=idx, column=1, value=ch["parameter"])
        ws4.cell(row=idx, column=2, value=ch["permeate"])
        ws4.cell(row=idx, column=3, value=ch["limit"])
        passed = bool(ch["pass"])
        ws4.cell(row=idx, column=4, value=("CUMPLE" if is_es else "PASS") if passed else ("EXCEDE" if is_es else "FAIL"))
        _apply_row_style(ws4, idx, 4, zebra=(idx % 2 == 1))
        bg, fg = (GREEN_BG, GREEN_FG) if passed else (RED_BG, RED_FG)
        ws4.cell(row=idx, column=4).fill = PatternFill("solid", fgColor=bg)
        ws4.cell(row=idx, column=4).font = Font(name="Calibri", size=10, bold=True, color=fg)

    r_al = 6 + len(checks) + 2
    _style_section_header(ws4, r_al, "B. Alertas del Motor Experto de Pretratamiento" if is_es else "B. Expert Pretreatment Engine Alerts", ncols=4)
    _style_table_headers(ws4, r_al + 1, ["Severidad", "Código", "Descripción / Recomendación", ""] if is_es else ["Severity", "Code", "Description / Recommendation", ""])
    if not design.alerts:
        ws4.cell(row=r_al + 2, column=1, value="GREEN")
        ws4.cell(row=r_al + 2, column=2, value="OK")
        ws4.cell(row=r_al + 2, column=3, value="Sin alertas críticas de pretratamiento." if is_es else "No critical pretreatment alerts.")
        _apply_row_style(ws4, r_al + 2, 4)
    else:
        for offset, al in enumerate(design.alerts):
            rr = r_al + 2 + offset
            ws4.cell(row=rr, column=1, value=al["severity"])
            ws4.cell(row=rr, column=2, value=al["code"])
            ws4.merge_cells(start_row=rr, start_column=3, end_row=rr, end_column=4)
            ws4.cell(row=rr, column=3, value=al["message"])
            _apply_row_style(ws4, rr, 4, zebra=(rr % 2 == 1))
            bg, fg = _status_colors(al["severity"])
            ws4.cell(row=rr, column=1).fill = PatternFill("solid", fgColor=bg)
            ws4.cell(row=rr, column=1).font = Font(name="Calibri", size=10, bold=True, color=fg)
    _autofit_columns(ws4)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ---------------------------------------------------------
# 2. Multi-Well Batch Screening Excel Export
# ---------------------------------------------------------
def export_batch_to_excel(
    batch_df: pd.DataFrame,
    geo_summary: Optional[Dict[str, Any]] = None,
    audit_report: Optional[Dict[str, Any]] = None,
    lang: str = "es",
    company_name: str = "Hydronium",
) -> bytes:
    """Export multi-well screening table + geodetic rescue audit into styled .xlsx."""
    is_es = lang == "es"
    wb = Workbook()

    ws = wb.active
    ws.title = "Screening_MultiPozo" if is_es else "MultiWell_Screening"
    ncols = max(len(batch_df.columns), 4)
    _style_title_banner(
        ws,
        f"{company_name} — {'Screening Técnico-Económico Multi-Pozo' if is_es else 'Multi-Well Technical-Economic Screening'}",
        f"{'Total pozos' if is_es else 'Total wells'}: {len(batch_df)} | {datetime.date.today().isoformat()}",
        ncols=ncols,
    )

    headers = list(batch_df.columns)
    _style_table_headers(ws, 4, headers)

    for r_idx, (_, row) in enumerate(batch_df.iterrows(), start=5):
        for c_idx, col in enumerate(headers, start=1):
            val = row[col]
            if pd.isna(val):
                val = None
            ws.cell(row=r_idx, column=c_idx, value=val)
        _apply_row_style(ws, r_idx, ncols, zebra=(r_idx % 2 == 1))
        if "Status" in headers:
            sc_col = headers.index("Status") + 1
            code = str(row["Status"]).upper()
            bg, fg = _status_colors(code)
            ws.cell(row=r_idx, column=sc_col).fill = PatternFill("solid", fgColor=bg)
            ws.cell(row=r_idx, column=sc_col).font = Font(name="Calibri", size=10, bold=True, color=fg)

    ws.auto_filter.ref = f"A4:{get_column_letter(ncols)}{4 + len(batch_df)}"
    ws.freeze_panes = "B5"
    _autofit_columns(ws)

    # Second sheet: Audit & Geodetic Rescue
    ws_a = wb.create_sheet("Auditoria_ETL_Geo" if is_es else "ETL_Geo_Audit")
    _style_title_banner(
        ws_a,
        "Auditoría de Ingesta ETL y Rescate Geodésico PSAD56 ↔ WGS84" if is_es else "ETL Ingestion & PSAD56 ↔ WGS84 Geodetic Rescue Audit",
        f"{company_name} v1.0",
        ncols=3,
    )
    row_ptr = 4
    if audit_report:
        _style_section_header(ws_a, row_ptr, "1. Auditoría de Laboratorio (ETL)" if is_es else "1. Lab Ingestion Audit (ETL)", ncols=3)
        _style_table_headers(ws_a, row_ptr + 1, ["Campo", "Valor", ""] if is_es else ["Field", "Value", ""])
        items = [
            ("Dataset", audit_report.get("dataset_label", "-")),
            ("Filas cargadas" if is_es else "Rows loaded", audit_report.get("rows_loaded", 0)),
            ("Conversiones aplicadas" if is_es else "Conversions applied", "; ".join(audit_report.get("conversions_applied", [])) or "Ninguna"),
            ("Valores <LD censurados" if is_es else "Censored <LD counts", str(audit_report.get("censored_ld_counts", {}))),
            ("Analitos críticos faltantes" if is_es else "Missing critical analytes", ", ".join(audit_report.get("missing_critical_params", [])) or "Ninguno"),
        ]
        for idx, (k, v) in enumerate(items, start=row_ptr + 2):
            ws_a.cell(row=idx, column=1, value=k)
            ws_a.merge_cells(start_row=idx, start_column=2, end_row=idx, end_column=3)
            ws_a.cell(row=idx, column=2, value=v)
            _apply_row_style(ws_a, idx, 3, zebra=(idx % 2 == 1))
        row_ptr += len(items) + 4

    if geo_summary:
        _style_section_header(ws_a, row_ptr, "2. Rescate Geodésico Piezometría" if is_es else "2. Piezometry Geodetic Rescue", ncols=3)
        _style_table_headers(ws_a, row_ptr + 1, ["Métrica", "Valor", ""] if is_es else ["Metric", "Value", ""])
        g_items = [
            ("Estado" if is_es else "Status", geo_summary.get("status", "-")),
            ("Pozos emparejados" if is_es else "Matched wells", f"{geo_summary.get('matched_wells', 0)} / {geo_summary.get('total_wells', 0)} ({geo_summary.get('match_rate_pct', 0)}%)"),
            ("Cobertura de profundidad" if is_es else "Depth coverage", f"{geo_summary.get('depth_coverage_count', 0)} ({geo_summary.get('depth_coverage_pct', 0)}%)"),
            ("Métodos aplicados" if is_es else "Methods used", str(geo_summary.get("method_counts", {}))),
            ("PR negativos depurados" if is_es else "Negative PR sanitized", geo_summary.get("pr_negative_sanitized", 0)),
        ]
        for idx, (k, v) in enumerate(g_items, start=row_ptr + 2):
            ws_a.cell(row=idx, column=1, value=k)
            ws_a.merge_cells(start_row=idx, start_column=2, end_row=idx, end_column=3)
            ws_a.cell(row=idx, column=2, value=v)
            _apply_row_style(ws_a, idx, 3, zebra=(idx % 2 == 1))
    _autofit_columns(ws_a)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ---------------------------------------------------------
# 3. White-Label Technical Sheet + Commercial Proposal PDF
# ---------------------------------------------------------
def generate_whitelabel_pdf(
    design: PlantDesignResult,
    econ: EconomicsResult,
    cost_factors: Optional[Dict[str, Any]] = None,
    currency_code: str = "USD",
    unit_system: str = "metric",
    lang: str = "es",
    company_name: str = "Hydronium",
    company_contact: str = "engineering@hydronium.io | www.hydronium.io",
    client_name: str = "Cliente / Proyecto BWRO",
    logo_bytes: Optional[bytes] = None,
) -> bytes:
    """Generate a polished White-Label PDF Technical Sheet + Commercial Proposal."""
    cf = cost_factors if cost_factors is not None else load_cost_factors()
    is_es = lang == "es"
    fu = flow_unit_label(unit_system)
    pu = pressure_unit_label(unit_system)
    tu = temp_unit_label(unit_system)
    flu = flux_unit_label(unit_system)
    date_str = datetime.date.today().strftime("%Y-%m-%d")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{company_name} - {design.well_id}",
    )

    styles = getSampleStyleSheet()
    navy_rl = colors.HexColor("#1B365D")
    slate_rl = colors.HexColor("#2C5282")
    light_rl = colors.HexColor("#F2F6FA")
    border_rl = colors.HexColor("#CBD5E0")
    muted_rl = colors.HexColor("#4A5568")

    st_brand = ParagraphStyle("Brand", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=16, textColor=navy_rl, leading=20)
    st_sub = ParagraphStyle("Sub", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, textColor=muted_rl, leading=11)
    st_title = ParagraphStyle("DocTitle", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=12.5, textColor=colors.white, leading=16)
    st_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, textColor=navy_rl, spaceBefore=10, spaceAfter=4)
    st_body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, textColor=colors.HexColor("#1A202C"), leading=11.5)
    st_small = ParagraphStyle("Small", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=7.5, textColor=muted_rl, leading=10)

    story: List[Any] = []

    # Header block with optional custom logo
    left_cell: Any
    if logo_bytes:
        try:
            img_io = io.BytesIO(logo_bytes)
            rl_img = RLImage(img_io, width=32 * mm, height=14 * mm, kind="proportional")
            left_cell = rl_img
        except Exception:
            left_cell = Paragraph(company_name, st_brand)
    else:
        left_cell = Paragraph(company_name, st_brand)

    meta_text = (
        f"<b>{company_name}</b><br/>{company_contact}<br/>"
        f"{'Fecha' if is_es else 'Date'}: {date_str} | {'Cliente' if is_es else 'Client'}: {client_name}"
    )
    hdr_tbl = Table([[left_cell, Paragraph(meta_text, ParagraphStyle("MetaR", parent=st_sub, alignment=2))]], colWidths=[55 * mm, 123 * mm])
    hdr_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 3 * mm))

    # Navy title banner
    banner_tbl = Table([[Paragraph(f"{tr('pdf_title', lang)} — {design.well_id}", st_title)]], colWidths=[178 * mm])
    banner_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), navy_rl),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(banner_tbl)
    story.append(Spacer(1, 3 * mm))

    def _make_table(data: List[List[Any]], col_widths: List[float], right_cols: Optional[List[int]] = None) -> Table:
        t = Table(data, colWidths=col_widths, repeatRows=1)
        cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), navy_rl),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_rl]),
            ("GRID", (0, 0), (-1, -1), 0.4, border_rl),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]
        for rc in (right_cols or []):
            cmds.append(("ALIGN", (rc, 1), (rc, -1), "RIGHT"))
        t.setStyle(TableStyle(cmds))
        return t

    # Section 1: Executive Summary & KPIs
    story.append(Paragraph(tr("pdf_sec_summary", lang), st_h2))
    status_hex = {"GREEN": "#155724", "AMBER": "#856404", "RED": "#721C24"}.get(design.status_code, "#1B365D")
    story.append(Paragraph(f"<font color='{status_hex}'><b>{design.status_label}</b></font> — {design.train_label}", st_body))
    story.append(Spacer(1, 2 * mm))

    kpi_data = [
        ["KPI", "Valor / Value", "KPI", "Valor / Value"],
        [tr("flow_target_label", lang), f"{flow_from_m3h(design.q_permeate_m3h, unit_system):.2f} {fu}", tr("kpi_recovery", lang), f"{design.recovery_Y*100:.1f}% ({design.limiting_factor_label})"],
        [tr("kpi_feed_flow", lang), f"{flow_from_m3h(design.q_feed_m3h, unit_system):.2f} {fu}", tr("kpi_reject_flow", lang), f"{flow_from_m3h(design.q_concentrate_m3h, unit_system):.2f} {fu}"],
        [tr("kpi_feed_pressure", lang), f"{pressure_from_bar(design.p_feed_design_bar, unit_system):.1f} {pu} (Pump: {pressure_from_bar(design.p_feed_sizing_bar, unit_system):.1f})", tr("kpi_sec_total", lang), f"{design.sec_total_con_erd_kwh_m3:.3f} kWh/m³ (RO: {design.sec_ro_con_erd_kwh_m3:.3f})"],
        [tr("kpi_capex", lang), format_currency(econ.capex_total_usd, currency_code, cf, 0), tr("kpi_sell_price", lang), format_currency(econ.suggested_sell_price_usd, currency_code, cf, 0)],
        [tr("kpi_opex_m3", lang), f"{format_currency(econ.opex_total_usd_m3, currency_code, cf, 3)}/m³", tr("kpi_lcow", lang), f"{format_currency(econ.lcow_usd_m3, currency_code, cf, 3)}/m³"],
    ]
    story.append(_make_table(kpi_data, [44 * mm, 45 * mm, 44 * mm, 45 * mm]))

    # Section 2: Water Quality & Davies Scaling
    story.append(Paragraph(tr("pdf_sec_water", lang), st_h2))
    w = design.water
    sc = design.scaling
    w_tbl = [
        ["Parámetro / Parameter", "Cruda / Feed", "Permeado / Perm", "Índice Davies / Index", "Valor / Limit"],
        ["TDS (mg/L)", f"{w.TDS:.1f}", f"{design.permeate_quality['TDS']:.1f}", "CBE (%)", f"{design.ion_balance.cbe_pct:+.2f}% ({design.ion_balance.status})"],
        ["pH / Temp", f"{w.pH:.2f} / {temp_from_c(w.Temp_C, unit_system):.1f}{tu}", f"{design.permeate_quality['pH']:.2f}", "CaSO4 Sat (%)", f"{sc.CaSO4_sat_pct:.1f}% (<=230%)"],
        ["Cl / SO4 (mg/L)", f"{w.Cl:.1f} / {w.SO4:.1f}", f"{design.permeate_quality['Cl']:.1f} / {design.permeate_quality['SO4']:.1f}", "SrSO4 Sat (%)", f"{sc.SrSO4_sat_pct:.1f}% (<=800%)"],
        ["SiO2 (mg/L)", f"{w.SiO2:.1f}", f"{w.SiO2*0.02:.2f}", "BaSO4 Sat (%)", f"{sc.BaSO4_sat_pct:.1f}% (<=6000%)"],
        ["B / As (mg/L)", f"{w.B:.3f} / {w.As:.4f}", f"{design.permeate_quality['B']:.3f} / {design.permeate_quality['As']:.4f}", "SiO2 / LSI Conc.", f"{sc.SiO2_conc_mgL:.1f} mg/L / LSI {sc.LSI_conc:.2f}"],
    ]
    story.append(_make_table(w_tbl, [34 * mm, 36 * mm, 34 * mm, 37 * mm, 37 * mm]))

    # Section 3: Hydraulics, Membrane Array & Energy
    story.append(Paragraph(tr("pdf_sec_hydraulics", lang), st_h2))
    hyd_tbl = [
        ["Elemento / Element", "Arreglo / Array", f"Flux ({flu})", "SEC Pozo", "SEC Pretrat", "SEC RO (c/ERD)", "SEC Aux"],
        [
            design.membrane.model,
            design.stage_array_str,
            f"{flux_from_lmh(design.actual_flux_lmh, unit_system):.1f}",
            f"{design.sec_pozo_kwh_m3:.3f}",
            f"{design.sec_pretrat_kwh_m3:.3f}",
            f"{design.sec_ro_con_erd_kwh_m3:.3f}",
            f"{design.sec_aux_kwh_m3:.3f}",
        ],
    ]
    story.append(_make_table(hyd_tbl, [30 * mm, 36 * mm, 20 * mm, 22 * mm, 23 * mm, 27 * mm, 20 * mm], right_cols=[2, 3, 4, 5, 6]))

    if design.seasonal_summary:
        ss = design.seasonal_summary
        story.append(Spacer(1, 1.5 * mm))
        story.append(
            Paragraph(
                f"<b>{'Estacionalidad' if is_es else 'Seasonality'}:</b> "
                f"T_min={temp_from_c(ss['temp_min_c'], unit_system):.1f}{tu} -> P={pressure_from_bar(ss['p_feed_winter_bar'], unit_system):.1f} {pu} | "
                f"T_max={temp_from_c(ss['temp_max_c'], unit_system):.1f}{tu} -> TDS_perm={ss['tds_perm_summer_mgL']} mg/L, B_perm={ss['boron_perm_summer_mgL']} mg/L",
                st_body,
            )
        )

    # Section 4: Regulatory Compliance & Alerts
    story.append(Paragraph(tr("pdf_sec_norms", lang), st_h2))
    norm_lbl = design.norm_compliance["norm_name_es" if is_es else "norm_name_en"]
    pass_txt = ("CUMPLE" if is_es else "PASS") if design.norm_compliance["all_pass"] else ("REQUIERE PULIDO: " if is_es else "POLISHING REQUIRED: ") + ", ".join(design.norm_compliance["failed_params"])
    story.append(Paragraph(f"<b>{norm_lbl}:</b> {pass_txt}", st_body))
    if design.alerts:
        for al in design.alerts[:6]:
            story.append(Paragraph(f"• <b>[{al['severity']}]</b> {al['message']}", st_body))

    # Section 5: BOM, CAPEX & OPEX
    story.append(Paragraph(tr("pdf_sec_economics", lang), st_h2))
    bom_rows = [["Cód.", "Descripción del Equipo / Equipment", "Cant.", f"Unit. ({currency_code})", f"Subtotal ({currency_code})"]]
    for item in econ.bom_items:
        bom_rows.append([
            item.code,
            Paragraph(item.description, st_body),
            f"{item.qty:g} {item.unit}",
            format_currency(item.unit_cost_usd, currency_code, cf, 0),
            format_currency(item.subtotal_usd, currency_code, cf, 0),
        ])
    bom_rows.append(["EXW", Paragraph(f"<b>{'Subtotal Equipos (EXW)' if is_es else 'Equipment Subtotal (EXW)'}</b>", st_body), "", "", format_currency(econ.equipment_exw_usd, currency_code, cf, 0)])
    bom_rows.append(["AACE", Paragraph(f"<b>{'Indirectos + Instalación + Contingencia' if is_es else 'Indirects + Installation + Contingency'}</b>", st_body), "", "", format_currency(econ.capex_total_usd - econ.equipment_exw_usd, currency_code, cf, 0)])
    bom_rows.append(["CAPEX", Paragraph(f"<b>{'CAPEX TOTAL ESTIMADO (AACE Clase 4)' if is_es else 'TOTAL ESTIMATED CAPEX (AACE Class 4)'}</b>", st_body), "", "", format_currency(econ.capex_total_usd, currency_code, cf, 0)])
    bom_rows.append(["OFERTA", Paragraph(f"<b>{'PRECIO DE VENTA SUGERIDO' if is_es else 'SUGGESTED COMMERCIAL PRICE'}</b>", st_body), "", "", format_currency(econ.suggested_sell_price_usd, currency_code, cf, 0)])
    story.append(_make_table(bom_rows, [16 * mm, 88 * mm, 16 * mm, 28 * mm, 30 * mm], right_cols=[2, 3, 4]))

    story.append(Spacer(1, 4 * mm))
    disc_tbl = Table([[Paragraph(tr("pdf_disclaimer", lang), st_small)]], colWidths=[178 * mm])
    disc_tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), light_rl), ("BOX", (0, 0), (-1, -1), 0.5, slate_rl), ("PADDING", (0, 0), (-1, -1), 6)]))
    story.append(disc_tbl)

    doc.build(story)
    buf.seek(0)
    return buf.getvalue()
