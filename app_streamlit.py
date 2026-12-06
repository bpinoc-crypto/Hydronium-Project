"""
Hydronium v1.0 - Streamlit Web Application
Brand-Agnostic BWRO Conceptual Engineering, Multi-Well Screening & CAPEX/OPEX Platform
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from hydronium_engine import (
    DesignConfig,
    MembraneSpec,
    SOURCE_FLUX_LMH,
    WaterSample,
    estimate_plant_economics,
    export_batch_to_excel,
    export_design_to_excel,
    flow_from_m3h,
    flow_to_m3h,
    flow_unit_label,
    flux_from_lmh,
    flux_unit_label,
    format_currency,
    generate_whitelabel_pdf,
    ingest_lab_dataframe,
    load_cost_factors,
    load_membranes,
    load_norms,
    pressure_from_bar,
    pressure_unit_label,
    read_tabular_file,
    rescue_piezometry_datum,
    simulate_ro_plant,
    temp_from_c,
    temp_to_c,
    temp_unit_label,
    tr,
)

BASE_DIR = Path(__file__).resolve().parent
DEMO_DIR = BASE_DIR / "demo_data"

st.set_page_config(
    page_title="Hydronium v1.0 | BWRO Engineering",
    page_icon="💧",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle custom CSS for polished KPI cards and traffic lights
st.markdown(
    """
    <style>
    .status-banner {
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        font-weight: 600;
        margin-bottom: 0.75rem;
        border-left: 6px solid;
    }
    .status-GREEN { background: #D4EDDA; color: #155724; border-color: #28A745; }
    .status-AMBER { background: #FFF3CD; color: #856404; border-color: #FFC107; }
    .status-RED   { background: #F8D7DA; color: #721C24; border-color: #DC3545; }
    .small-muted  { color: #4A5568; font-size: 0.85rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# Session-State Editable Catalog Initialization
# ---------------------------------------------------------
if "membranes_raw" not in st.session_state:
    st.session_state["membranes_raw"] = [m.__dict__.copy() for m in load_membranes()]
if "norms_catalog" not in st.session_state:
    st.session_state["norms_catalog"] = load_norms()
if "cost_factors" not in st.session_state:
    st.session_state["cost_factors"] = load_cost_factors()


def get_active_membranes() -> List[MembraneSpec]:
    return [MembraneSpec(**row) for row in st.session_state["membranes_raw"]]


# ---------------------------------------------------------
# Global Sidebar Configuration
# ---------------------------------------------------------
with st.sidebar:
    lang = st.radio(
        "Idioma / Language",
        options=["es", "en"],
        format_func=lambda x: "🇪🇸 Español" if x == "es" else "🇺🇸 English",
        horizontal=True,
    )
    is_es = lang == "es"

    st.header(tr("sidebar_config", lang))

    unit_system = st.radio(
        tr("units_label", lang),
        options=["metric", "imperial"],
        format_func=lambda u: tr("units_metric" if u == "metric" else "units_imperial", lang),
    )

    profile = st.selectbox(
        tr("profile_label", lang),
        options=["standard", "conservative", "custom"],
        format_func=lambda p: tr(f"profile_{p}", lang),
    )

    norms_cat = st.session_state["norms_catalog"]
    norm_keys = list(norms_cat.keys())
    norm_key = st.selectbox(
        tr("norm_label", lang),
        options=norm_keys,
        format_func=lambda k: norms_cat[k]["name_es" if is_es else "name_en"],
    )

    cf = st.session_state["cost_factors"]
    currency_code = st.selectbox(
        tr("currency_label", lang),
        options=list(cf["currencies"].keys()),
        index=0,
    )

    elec_tariff = st.number_input(
        tr("elec_tariff_label", lang),
        min_value=0.02,
        max_value=0.80,
        value=float(cf["opex_defaults"]["electricity_usd_kwh"]),
        step=0.01,
        format="%.3f",
    )

    mat_keys = list(cf["material_factors"].keys())
    material_key = st.selectbox(
        tr("material_label", lang),
        options=mat_keys,
        index=min(1, len(mat_keys) - 1),
        format_func=lambda k: cf["material_factors"][k]["label_es" if is_es else "label_en"],
    )

    commercial_margin_pct = st.slider(
        tr("commercial_margin_label", lang),
        min_value=0,
        max_value=60,
        value=int(round(cf["aace_class4_factors"]["commercial_margin_pct"] * 100)),
        step=1,
    ) / 100.0

    st.divider()
    st.subheader(tr("whitelabel_header", lang))
    company_name = st.text_input(tr("company_name_label", lang), value="Hydronium")
    company_contact = st.text_input(tr("company_contact_label", lang), value="engineering@hydronium.io | www.hydronium.io")
    client_name = st.text_input(tr("client_name_label", lang), value="Proyecto BWRO Conceptual")
    logo_file = st.file_uploader(tr("logo_upload_label", lang), type=["png", "jpg", "jpeg"])
    logo_bytes = logo_file.getvalue() if logo_file is not None else None


# ---------------------------------------------------------
# Header Banner
# ---------------------------------------------------------
st.title(f"💧 {tr('app_title', lang)}")
st.caption(f"{tr('app_subtitle', lang)}  |  **{tr('version_badge', lang)}**")

membranes = get_active_membranes()
fu = flow_unit_label(unit_system)
pu = pressure_unit_label(unit_system)
tu = temp_unit_label(unit_system)
flu = flux_unit_label(unit_system)

tab1, tab2, tab3, tab4 = st.tabs([
    tr("tab_single", lang),
    tr("tab_batch", lang),
    tr("tab_compare", lang),
    tr("tab_catalog", lang),
])


# =========================================================
# TAB 1: SINGLE WELL PLANT DESIGNER
# =========================================================
with tab1:
    c_in, c_out = st.columns([1.05, 1.95], gap="large")

    with c_in:
        st.subheader("Parámetros de Entrada" if is_es else "Design Inputs")
        well_id = st.text_input(tr("well_id_label", lang), value="POZO-CAPLINA-01")
        input_mode = st.radio(
            tr("input_mode_label", lang),
            options=["lab", "quick"],
            format_func=lambda m: tr("mode_lab" if m == "lab" else "mode_quick", lang),
            horizontal=True,
        )

        col_f1, col_f2 = st.columns(2)
        with col_f1:
            q_target_disp = st.number_input(
                f"{tr('flow_target_label', lang)} ({fu})",
                min_value=0.5,
                max_value=5000.0,
                value=round(flow_from_m3h(15.0, unit_system), 2),
                step=1.0,
            )
            q_target_m3h = flow_to_m3h(q_target_disp, unit_system)
        with col_f2:
            temp_disp = st.number_input(
                f"{tr('temp_design_label', lang)} ({tu})",
                min_value=float(temp_from_c(5.0, unit_system)),
                max_value=float(temp_from_c(45.0, unit_system)),
                value=round(temp_from_c(22.0, unit_system), 1),
                step=0.5,
            )
            temp_c = temp_to_c(temp_disp, unit_system)

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            prof_m = st.number_input(tr("well_depth_label", lang), min_value=0.0, max_value=400.0, value=55.0, step=5.0)
        with col_d2:
            drawdown_m = st.number_input(tr("drawdown_label", lang), min_value=0.0, max_value=120.0, value=12.0, step=2.0)

        source_type = st.selectbox(
            tr("source_type_label", lang),
            options=list(SOURCE_FLUX_LMH.keys()),
            format_func=lambda k: SOURCE_FLUX_LMH[k]["label_es" if is_es else "label_en"],
        )

        mem_idx_default = next((i for i, m in enumerate(membranes) if m.id == "BW30-400"), 0)
        selected_membrane = st.selectbox(
            tr("membrane_select_label", lang),
            options=membranes,
            index=mem_idx_default,
            format_func=lambda m: m.display_name,
        )

        c_chk1, c_chk2 = st.columns(2)
        with c_chk1:
            use_antiscalant = st.checkbox(tr("use_antiscalant_label", lang), value=True)
        with c_chk2:
            evaluate_erd = st.checkbox(tr("evaluate_erd_label", lang), value=True)

        evaluate_seasonal = st.checkbox(tr("seasonal_toggle", lang), value=True)
        t_min_c, t_max_c = 15.0, 29.0
        if evaluate_seasonal:
            cs1, cs2 = st.columns(2)
            with cs1:
                t_min_disp = st.number_input(
                    f"{tr('temp_min_label', lang)} ({tu})",
                    value=round(temp_from_c(15.0, unit_system), 1),
                    step=0.5,
                )
                t_min_c = temp_to_c(t_min_disp, unit_system)
            with cs2:
                t_max_disp = st.number_input(
                    f"{tr('temp_max_label', lang)} ({tu})",
                    value=round(temp_from_c(29.0, unit_system), 1),
                    step=0.5,
                )
                t_max_c = temp_to_c(t_max_disp, unit_system)

        custom_y = custom_flux = custom_ff = custom_el_pv = None
        if profile == "custom":
            with st.expander("Ajustes Personalizados / Custom Overrides", expanded=True):
                cc1, cc2 = st.columns(2)
                custom_y = cc1.slider("Recovery Y (%)", 35, 85, 72) / 100.0
                custom_flux = cc2.number_input("Flux (LMH)", 10.0, 35.0, 22.0, 0.5)
                cc3, cc4 = st.columns(2)
                custom_ff = cc3.slider("Fouling Factor (FF)", 0.65, 1.00, 0.85, 0.01)
                custom_el_pv = cc4.number_input("Elements / Vessel", 1, 7, 4, 1)

        st.divider()
        if input_mode == "quick":
            q1, q2 = st.columns(2)
            tds_q = q1.number_input("TDS (mg/L)", 100.0, 40000.0, 2200.0, 50.0)
            ph_q = q2.number_input("pH", 2.0, 11.0, 7.5, 0.1)
            q3, q4 = st.columns(2)
            b_q = q3.number_input("Boro / Boron (mg/L)", 0.0, 20.0, 1.8, 0.1)
            sio2_q = q4.number_input("SiO2 (mg/L)", 0.0, 180.0, 48.0, 2.0)
            q5, q6 = st.columns(2)
            cl2_q = q5.number_input("Cl2 libre (mg/L)", 0.0, 5.0, 0.0, 0.05)
            sdi_q = q6.number_input("SDI15", 0.5, 6.5, 3.0, 0.2)
            water_sample = WaterSample.from_quick_mode(
                well_id=well_id,
                tds_mgL=tds_q,
                pH=ph_q,
                temp_c=temp_c,
                prof_m=prof_m,
                drawdown_m=drawdown_m,
                sdi=sdi_q,
                cl2=cl2_q,
                boron=b_q,
                silica=sio2_q,
            )
        else:
            st.markdown("**Análisis Fisicoquímico (mg/L)**" if is_es else "**Lab Water Analysis (mg/L)**")
            l1, l2, l3 = st.columns(3)
            pH_in = l1.number_input("pH", 2.0, 11.5, 7.6, 0.1)
            TDS_in = l2.number_input("TDS", 50.0, 45000.0, 2350.0, 50.0)
            SDI_in = l3.number_input("SDI15", 0.5, 6.5, 2.8, 0.2)

            i1, i2, i3 = st.columns(3)
            Ca_in = i1.number_input("Ca²⁺", 0.0, 3000.0, 195.0, 5.0)
            Mg_in = i2.number_input("Mg²⁺", 0.0, 2000.0, 68.0, 5.0)
            Na_in = i3.number_input("Na⁺", 0.0, 15000.0, 495.0, 10.0)

            i4, i5, i6 = st.columns(3)
            K_in = i4.number_input("K⁺", 0.0, 1000.0, 28.0, 1.0)
            Cl_in = i5.number_input("Cl⁻", 0.0, 25000.0, 780.0, 10.0)
            SO4_in = i6.number_input("SO₄²⁻", 0.0, 6000.0, 560.0, 10.0)

            i7, i8, i9 = st.columns(3)
            HCO3_in = i7.number_input("HCO₃⁻", 0.0, 2000.0, 175.0, 5.0)
            NO3_in = i8.number_input("NO₃⁻", 0.0, 500.0, 22.0, 1.0)
            SiO2_in = i9.number_input("SiO₂", 0.0, 200.0, 54.0, 2.0)

            t1, t2, t3 = st.columns(3)
            B_in = t1.number_input("B (Boro)", 0.0, 25.0, 2.2, 0.1)
            As_in = t2.number_input("As", 0.0, 2.0, 0.022, 0.002, format="%.4f")
            Fe_in = t3.number_input("Fe", 0.0, 10.0, 0.03, 0.01, format="%.3f")

            t4, t5, t6 = st.columns(3)
            Sr_in = t4.number_input("Sr²⁺", 0.0, 50.0, 2.2, 0.2)
            Ba_in = t5.number_input("Ba²⁺", 0.0, 5.0, 0.06, 0.01, format="%.3f")
            Cl2_in = t6.number_input("Cl₂ libre", 0.0, 5.0, 0.0, 0.05)

            water_sample = WaterSample(
                well_id=well_id,
                is_quick_mode=False,
                pH=pH_in,
                Temp_C=temp_c,
                TDS=TDS_in,
                Ca=Ca_in,
                Mg=Mg_in,
                Na=Na_in,
                K=K_in,
                Sr=Sr_in,
                Ba=Ba_in,
                Cl=Cl_in,
                SO4=SO4_in,
                HCO3=HCO3_in,
                NO3=NO3_in,
                SiO2=SiO2_in,
                B=B_in,
                As=As_in,
                Fe=Fe_in,
                Cl2=Cl2_in,
                SDI=SDI_in,
                Prof_m=prof_m,
                Drawdown_m=drawdown_m,
            )

        # Save in session state for Tab 3 (Multi-brand benchmarker)
        st.session_state["last_water_sample"] = water_sample

    # Run Engineering + Economics Simulation
    design_cfg = DesignConfig(
        target_permeate_m3h=q_target_m3h,
        profile=profile,
        source_type=source_type,
        use_antiscalant=use_antiscalant,
        evaluate_erd=evaluate_erd,
        norm_key=norm_key,
        evaluate_seasonal=evaluate_seasonal,
        temp_min_c=t_min_c,
        temp_max_c=t_max_c,
        custom_recovery_Y=custom_y,
        custom_flux_lmh=custom_flux,
        custom_ff=custom_ff,
        custom_elements_per_vessel=custom_el_pv,
        lang=lang,
    )
    st.session_state["last_design_cfg"] = design_cfg

    design = simulate_ro_plant(water_sample, selected_membrane, design_cfg, norms_catalog=norms_cat)
    econ = estimate_plant_economics(
        design,
        cost_factors=cf,
        material_key=material_key,
        electricity_usd_kwh=elec_tariff,
        commercial_margin_pct=commercial_margin_pct,
        profile=profile,
        lang=lang,
    )

    with c_out:
        st.markdown(
            f'<div class="status-banner status-{design.status_code}">'
            f'{design.status_label}<br/><span style="font-weight:400;">{design.train_label}</span></div>',
            unsafe_allow_html=True,
        )

        # Top KPI Row 1
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(tr("kpi_recovery", lang), f"{design.recovery_Y*100:.1f}%", delta=design.limiting_factor_label, delta_color="off")
        k2.metric(tr("kpi_feed_pressure", lang), f"{pressure_from_bar(design.p_feed_design_bar, unit_system):.1f} {pu}", delta=f"Sizing: {pressure_from_bar(design.p_feed_sizing_bar, unit_system):.1f} {pu}", delta_color="off")
        k3.metric(tr("kpi_sec_total", lang), f"{design.sec_total_con_erd_kwh_m3:.3f} kWh/m³", delta=f"ERD -{design.sec_erd_saved_kwh_m3:.3f}" if design.erd_active else "No ERD")
        k4.metric(tr("kpi_elements", lang), f"{design.n_elements} el / {design.n_vessels} PV", delta=design.stage_array_str, delta_color="off")

        # Top KPI Row 2
        k5, k6, k7, k8 = st.columns(4)
        k5.metric(tr("kpi_capex", lang), format_currency(econ.capex_total_usd, currency_code, cf, 0), delta=f"{format_currency(econ.capex_per_m3d_usd, currency_code, cf, 0)}/(m³/d)", delta_color="off")
        k6.metric(tr("kpi_sell_price", lang), format_currency(econ.suggested_sell_price_usd, currency_code, cf, 0), delta=f"+{commercial_margin_pct*100:.0f}%", delta_color="off")
        k7.metric(tr("kpi_opex_m3", lang), f"{format_currency(econ.opex_total_usd_m3, currency_code, cf, 3)}/m³")
        k8.metric(tr("kpi_lcow", lang), f"{format_currency(econ.lcow_usd_m3, currency_code, cf, 3)}/m³", delta=f"TDS {design.permeate_quality['TDS']} | B {design.permeate_quality['B']} mg/L", delta_color="off")

        # Download Buttons (Auditable Excel & White-Label PDF)
        dl1, dl2 = st.columns(2)
        excel_bytes = export_design_to_excel(
            design, econ, cost_factors=cf, currency_code=currency_code, unit_system=unit_system,
            lang=lang, company_name=company_name, client_name=client_name,
        )
        pdf_bytes = generate_whitelabel_pdf(
            design, econ, cost_factors=cf, currency_code=currency_code, unit_system=unit_system,
            lang=lang, company_name=company_name, company_contact=company_contact,
            client_name=client_name, logo_bytes=logo_bytes,
        )
        dl1.download_button(
            label=f"📊 {tr('btn_download_excel', lang)}",
            data=excel_bytes,
            file_name=f"Hydronium_{design.well_id}_Memoria.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        dl2.download_button(
            label=f"📄 {tr('btn_download_pdf', lang)}",
            data=pdf_bytes,
            file_name=f"Hydronium_{design.well_id}_Propuesta.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

        # Charts Row (SEC Breakdown + Davies Scaling)
        ch1, ch2 = st.columns(2)
        with ch1:
            sec_df = pd.DataFrame({
                "Etapa": ["Pozo / Well", "Pretrat.", "RO", "Aux/CIP"],
                "Sin ERD": [design.sec_pozo_kwh_m3, design.sec_pretrat_kwh_m3, design.sec_ro_sin_erd_kwh_m3, design.sec_aux_kwh_m3],
                "Con ERD": [design.sec_pozo_kwh_m3, design.sec_pretrat_kwh_m3, design.sec_ro_con_erd_kwh_m3, design.sec_aux_kwh_m3],
            })
            fig_sec = go.Figure()
            fig_sec.add_bar(name="Sin ERD" if is_es else "w/o ERD", x=sec_df["Etapa"], y=sec_df["Sin ERD"], marker_color="#90CDF4")
            fig_sec.add_bar(name="Con ERD" if is_es else "w/ ERD", x=sec_df["Etapa"], y=sec_df["Con ERD"], marker_color="#1B365D")
            fig_sec.update_layout(
                title="SEC Completo (kWh/m³)" if is_es else "Complete SEC Breakdown (kWh/m³)",
                barmode="group", height=300, margin=dict(l=20, r=20, t=40, b=20), legend=dict(orientation="h", y=-0.2),
            )
            st.plotly_chart(fig_sec, use_container_width=True)

        with ch2:
            sc = design.scaling
            lim_caso4 = 230.0 if use_antiscalant else 100.0
            lim_srso4 = 800.0 if use_antiscalant else 100.0
            lim_baso4 = 6000.0 if use_antiscalant else 100.0
            lim_sio2 = 220.0 if use_antiscalant else sc.SiO2_solubility_mgL
            lim_lsi = 2.5 if use_antiscalant else 0.5
            sc_pct_df = pd.DataFrame({
                "Escalante": ["CaSO4", "SrSO4", "BaSO4", "SiO2", "LSI"],
                "% del Límite": [
                    100.0 * sc.CaSO4_sat_pct / lim_caso4,
                    100.0 * sc.SrSO4_sat_pct / lim_srso4,
                    100.0 * sc.BaSO4_sat_pct / lim_baso4,
                    100.0 * sc.SiO2_conc_mgL / lim_sio2,
                    max(0.0, 100.0 * sc.LSI_conc / lim_lsi),
                ],
            })
            bar_colors = ["#DC3545" if v > 100 else ("#FFC107" if v > 80 else "#2C5282") for v in sc_pct_df["% del Límite"]]
            fig_sc = go.Figure(go.Bar(x=sc_pct_df["Escalante"], y=sc_pct_df["% del Límite"], marker_color=bar_colors))
            fig_sc.add_hline(y=100, line_dash="dash", line_color="#DC3545")
            fig_sc.update_layout(
                title="Uso de Margen de Incrustación (% Límite)" if is_es else "Scaling Envelope Utilization (% Limit)",
                yaxis_title="% Limit", height=300, margin=dict(l=20, r=20, t=40, b=20),
            )
            st.plotly_chart(fig_sc, use_container_width=True)

        # Detail sub-tabs
        dt1, dt2, dt3, dt4 = st.tabs([
            "Alertas y Normativa" if is_es else "Alerts & Compliance",
            "Hidráulica y Estacionalidad" if is_es else "Hydraulics & Seasonality",
            "BOM y CAPEX" if is_es else "BOM & CAPEX",
            "OPEX y LCOW" if is_es else "OPEX & LCOW",
        ])

        with dt1:
            if design.alerts:
                for al in design.alerts:
                    if al["severity"] == "RED":
                        st.error(al["message"])
                    else:
                        st.warning(al["message"])
            else:
                st.success("Sin alertas críticas de pretratamiento." if is_es else "No critical pretreatment alerts.")

            st.caption(f"{tr('kpi_cbe', lang)}: **{design.ion_balance.cbe_pct:+.2f}%** ({design.ion_balance.status}) | "
                       f"Cations: {design.ion_balance.cations_meqL} meq/L | Anions: {design.ion_balance.anions_meqL} meq/L")
            chk_df = pd.DataFrame(design.norm_compliance["checks"])
            st.dataframe(chk_df, use_container_width=True, hide_index=True)

        with dt2:
            h_df = pd.DataFrame([
                {"Parámetro": tr("kpi_feed_flow", lang), "Valor": f"{flow_from_m3h(design.q_feed_m3h, unit_system):.2f} {fu}"},
                {"Parámetro": tr("flow_target_label", lang), "Valor": f"{flow_from_m3h(design.q_permeate_m3h, unit_system):.2f} {fu}"},
                {"Parámetro": tr("kpi_reject_flow", lang), "Valor": f"{flow_from_m3h(design.q_concentrate_m3h, unit_system):.2f} {fu}"},
                {"Parámetro": "Flux Real / Actual Flux", "Valor": f"{flux_from_lmh(design.actual_flux_lmh, unit_system):.2f} {flu}"},
                {"Parámetro": "Presión Osmótica Pared (π_fc)", "Valor": f"{pressure_from_bar(design.pi_fc_wall_bar, unit_system):.2f} {pu}"},
                {"Parámetro": "NDP / TCF", "Valor": f"{pressure_from_bar(design.ndp_bar, unit_system):.2f} {pu} / TCF={design.tcf_design}"},
                {"Parámetro": "Potencia Bombas (Pozo / Feed / HP)", "Valor": f"{design.well_pump_kw} / {design.feed_pump_kw} / {design.hp_pump_kw} kW"},
                {"Parámetro": "Equilibrio Boro (pKa / α_borato / Rechazo)", "Valor": f"pKa={design.boron_details['pKa_B']} | {design.boron_details['alpha_borate_pct']}% | {design.boron_details['boron_rejection_pct']}%"},
            ])
            st.dataframe(h_df, use_container_width=True, hide_index=True)
            if design.seasonal_summary:
                ss = design.seasonal_summary
                st.info(
                    f"**Invierno ({temp_from_c(ss['temp_min_c'], unit_system):.1f}{tu})**: P_feed = {pressure_from_bar(ss['p_feed_winter_bar'], unit_system):.1f} {pu}, TDS = {ss['tds_perm_winter_mgL']} mg/L, B = {ss['boron_perm_winter_mgL']} mg/L  \n"
                    f"**Verano ({temp_from_c(ss['temp_max_c'], unit_system):.1f}{tu})**: P_feed = {pressure_from_bar(ss['p_feed_summer_bar'], unit_system):.1f} {pu}, TDS = {ss['tds_perm_summer_mgL']} mg/L, B = {ss['boron_perm_summer_mgL']} mg/L"
                )

        with dt3:
            rate = float(cf["currencies"][currency_code]["rate_from_usd"])
            bom_df = pd.DataFrame([
                {
                    "Código": b.code,
                    "Equipo": b.description,
                    "Cant.": b.qty,
                    "Und.": b.unit,
                    f"Unit ({currency_code})": round(b.unit_cost_usd * rate, 2),
                    f"Subtotal ({currency_code})": round(b.subtotal_usd * rate, 2),
                }
                for b in econ.bom_items
            ])
            st.dataframe(bom_df, use_container_width=True, hide_index=True)

        with dt4:
            rate = float(cf["currencies"][currency_code]["rate_from_usd"])
            opex_df = pd.DataFrame({
                "Rubro": ["Energía", "Químicos", "Cartuchos", "Membranas", "Mantenimiento", "Amort. CAPEX"],
                f"{currency_code}/m³": [
                    round(econ.opex_energy_usd_m3 * rate, 4),
                    round(econ.opex_chemicals_usd_m3 * rate, 4),
                    round(econ.opex_cartridges_usd_m3 * rate, 4),
                    round(econ.opex_membranes_usd_m3 * rate, 4),
                    round(econ.opex_maintenance_usd_m3 * rate, 4),
                    round(econ.capex_amort_usd_m3 * rate, 4),
                ],
            })
            fig_op = px.pie(opex_df, names="Rubro", values=f"{currency_code}/m³", hole=0.45, title=f"Composición LCOW ({currency_code}/m³)")
            fig_op.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig_op, use_container_width=True)


# =========================================================
# TAB 2: MULTI-WELL BATCH SCREENING + PSAD56 RESCUE
# =========================================================
with tab2:
    st.subheader(tr("tab_batch", lang))
    bc1, bc2, bc3 = st.columns([1.4, 1.4, 1.0])
    lab_upload = bc1.file_uploader(tr("batch_upload_lab", lang), type=["xlsx", "xls", "csv"])
    piezo_upload = bc2.file_uploader(tr("batch_upload_piezo", lang), type=["xlsx", "xls", "csv"])
    with bc3:
        q_batch = st.number_input(tr("batch_flow_per_well", lang), 1.0, 500.0, 10.0, 1.0)
        depth_default = st.number_input(tr("batch_default_depth", lang), 0.0, 300.0, 45.0, 5.0)
        load_demo = st.button(f"🧪 {tr('batch_demo_btn', lang)}", use_container_width=True)

    if load_demo and (DEMO_DIR / "demo_wells_lab.xlsx").exists():
        st.session_state["batch_raw_lab"] = pd.read_excel(DEMO_DIR / "demo_wells_lab.xlsx")
        st.session_state["batch_label"] = "Demo_Costero_Volcanico"
        if (DEMO_DIR / "demo_piezometry_psad56.xlsx").exists():
            st.session_state["batch_raw_piezo"] = pd.read_excel(DEMO_DIR / "demo_piezometry_psad56.xlsx")

    if lab_upload is not None:
        st.session_state["batch_raw_lab"] = read_tabular_file(lab_upload, lab_upload.name)
        st.session_state["batch_label"] = lab_upload.name
    if piezo_upload is not None:
        st.session_state["batch_raw_piezo"] = read_tabular_file(piezo_upload, piezo_upload.name)

    if "batch_raw_lab" in st.session_state:
        df_clean, audit_rep = ingest_lab_dataframe(st.session_state["batch_raw_lab"], st.session_state.get("batch_label", "Lab"))
        geo_sum = None
        if "batch_raw_piezo" in st.session_state and st.session_state["batch_raw_piezo"] is not None:
            df_clean, geo_sum = rescue_piezometry_datum(df_clean, st.session_state["batch_raw_piezo"])

        # Audit summary banner
        a1, a2, a3 = st.columns(3)
        a1.metric("Pozos Ingeridos / Loaded", audit_rep["rows_loaded"])
        a2.metric("Conversiones ETL", len(audit_rep["conversions_applied"]))
        if geo_sum and geo_sum.get("status") == "ok":
            a3.metric("Rescate Geodésico PSAD56↔WGS84", f"{geo_sum['match_rate_pct']}%", delta=f"PR<0 fixed: {geo_sum['pr_negative_sanitized']}")
        else:
            a3.metric("Rescate Geodésico", "No cargado / Skipped")

        # Run batch simulation
        mem_batch = next((m for m in membranes if m.id == "BW30-400"), membranes[0])
        batch_rows: List[Dict[str, Any]] = []
        rate = float(cf["currencies"][currency_code]["rate_from_usd"])

        def _val(row, col, default):
            v = row.get(col, np.nan)
            return default if pd.isna(v) else float(v)

        for _, r in df_clean.iterrows():
            ws_item = WaterSample(
                well_id=str(r.get("Well_ID", "W")),
                pH=_val(r, "pH", 7.4),
                Temp_C=_val(r, "Temp_C", 22.0),
                TDS=_val(r, "TDS", 1500.0),
                Ca=_val(r, "Ca", 100.0),
                Mg=_val(r, "Mg", 40.0),
                Na=_val(r, "Na", 280.0),
                K=_val(r, "K", 15.0),
                Sr=_val(r, "Sr", 0.5),
                Ba=_val(r, "Ba", 0.03),
                Cl=_val(r, "Cl", 420.0),
                SO4=_val(r, "SO4", 300.0),
                HCO3=_val(r, "HCO3", 140.0),
                NO3=_val(r, "NO3", 10.0),
                F=_val(r, "F", 0.4),
                SiO2=_val(r, "SiO2", 35.0),
                B=_val(r, "B", 0.6),
                As=_val(r, "As", 0.005),
                Fe=_val(r, "Fe", 0.02),
                Mn=_val(r, "Mn", 0.01),
                Al=_val(r, "Al", 0.01),
                Cl2=_val(r, "Cl2", 0.0),
                SDI=_val(r, "SDI", 3.0),
                Prof_m=_val(r, "Prof_m", depth_default),
                missing_params=audit_rep["missing_critical_params"],
            )
            cfg_b = DesignConfig(
                target_permeate_m3h=q_batch,
                profile=profile,
                norm_key=norm_key,
                lang=lang,
            )
            res_b = simulate_ro_plant(ws_item, mem_batch, cfg_b, norms_catalog=norms_cat)
            ec_b = estimate_plant_economics(
                res_b, cost_factors=cf, material_key=material_key,
                electricity_usd_kwh=elec_tariff, commercial_margin_pct=commercial_margin_pct,
                profile=profile, lang=lang,
            )
            batch_rows.append({
                "Well_ID": res_b.well_id,
                "Status": res_b.status_code,
                "TDS_mgL": round(ws_item.TDS, 1),
                "B_mgL": round(ws_item.B, 2),
                "SiO2_mgL": round(ws_item.SiO2, 1),
                "Prof_m": round(ws_item.Prof_m, 1),
                "Metodo_Rescate": r.get("Metodo_Rescate", "-"),
                "Recovery_pct": round(res_b.recovery_Y * 100.0, 1),
                "Limiting": res_b.limiting_factor_label,
                "P_feed_bar": res_b.p_feed_design_bar,
                "SEC_Total_kWh_m3": res_b.sec_total_con_erd_kwh_m3,
                "TDS_Perm_mgL": res_b.permeate_quality["TDS"],
                "B_Perm_mgL": res_b.permeate_quality["B"],
                "Norm_Pass": res_b.norm_compliance["all_pass"],
                f"CAPEX_{currency_code}": round(ec_b.capex_total_usd * rate, 0),
                f"LCOW_{currency_code}_m3": round(ec_b.lcow_usd_m3 * rate, 3),
                "Train": res_b.train_label,
            })

        batch_df = pd.DataFrame(batch_rows)
        st.dataframe(batch_df, use_container_width=True, hide_index=True)

        p1, p2 = st.columns(2)
        with p1:
            fig_b1 = px.scatter(
                batch_df, x="TDS_mgL", y="SEC_Total_kWh_m3", color="Status",
                size=f"CAPEX_{currency_code}", hover_name="Well_ID",
                color_discrete_map={"GREEN": "#28A745", "AMBER": "#FFC107", "RED": "#DC3545"},
                title="TDS vs. SEC Total (Tamaño = CAPEX)" if is_es else "TDS vs. Total SEC (Size = CAPEX)",
            )
            st.plotly_chart(fig_b1, use_container_width=True)
        with p2:
            st_counts = batch_df["Status"].value_counts().reset_index()
            st_counts.columns = ["Status", "Count"]
            fig_b2 = px.bar(
                st_counts, x="Status", y="Count", color="Status",
                color_discrete_map={"GREEN": "#28A745", "AMBER": "#FFC107", "RED": "#DC3545"},
                title="Distribución por Semáforo" if is_es else "Traffic-Light Distribution",
            )
            st.plotly_chart(fig_b2, use_container_width=True)

        b_xlsx = export_batch_to_excel(batch_df, geo_summary=geo_sum, audit_report=audit_rep, lang=lang, company_name=company_name)
        st.download_button(
            label="📊 Descargar Screening Batch (.xlsx)" if is_es else "📊 Download Batch Screening (.xlsx)",
            data=b_xlsx,
            file_name="Hydronium_Batch_Screening.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        st.info("Sube un archivo Excel/CSV de laboratorio o pulsa el botón Demo para iniciar." if is_es else "Upload a lab Excel/CSV or click the Demo button to start.")


# =========================================================
# TAB 3: MULTI-BRAND MEMBRANE BENCHMARKER
# =========================================================
with tab3:
    st.subheader(tr("tab_compare", lang))
    w_cmp = st.session_state.get("last_water_sample", WaterSample())
    cfg_cmp = st.session_state.get("last_design_cfg", DesignConfig(lang=lang))
    size_filter = st.multiselect("Tamaño / Size", options=["4040", "8040"], default=["8040", "4040"])

    cmp_rows = []
    rate = float(cf["currencies"][currency_code]["rate_from_usd"])
    for m in membranes:
        if m.size not in size_filter:
            continue
        res_m = simulate_ro_plant(w_cmp, m, cfg_cmp, norms_catalog=norms_cat)
        ec_m = estimate_plant_economics(
            res_m, cost_factors=cf, material_key=material_key,
            electricity_usd_kwh=elec_tariff, commercial_margin_pct=commercial_margin_pct,
            profile=profile, lang=lang,
        )
        cmp_rows.append({
            "Brand": m.brand,
            "Model": m.model,
            "Size": m.size,
            "Type": m.type,
            "Elements": res_m.n_elements,
            "Vessels": res_m.n_vessels,
            f"P_feed ({pu})": round(pressure_from_bar(res_m.p_feed_design_bar, unit_system), 1),
            "SEC_Total": res_m.sec_total_con_erd_kwh_m3,
            "TDS_Perm": res_m.permeate_quality["TDS"],
            "B_Perm": res_m.permeate_quality["B"],
            "Norm_Pass": res_m.norm_compliance["all_pass"],
            f"CAPEX ({currency_code})": round(ec_m.capex_total_usd * rate, 0),
            f"LCOW ({currency_code}/m³)": round(ec_m.lcow_usd_m3 * rate, 4),
        })

    if cmp_rows:
        cmp_df = pd.DataFrame(cmp_rows).sort_values(f"LCOW ({currency_code}/m³)")
        st.dataframe(cmp_df, use_container_width=True, hide_index=True)
        fig_cmp = px.bar(
            cmp_df, x="Model", y=f"LCOW ({currency_code}/m³)", color="Brand",
            text=f"LCOW ({currency_code}/m³)",
            title=f"Comparativa Multimarca — LCOW ({currency_code}/m³) para {w_cmp.well_id}" if is_es else f"Multi-Brand LCOW Comparison ({currency_code}/m³) for {w_cmp.well_id}",
        )
        st.plotly_chart(fig_cmp, use_container_width=True)


# =========================================================
# TAB 4: EDITABLE CATALOG & COST FACTORS
# =========================================================
with tab4:
    st.subheader(tr("tab_catalog", lang))
    st.caption("Edita precios, permeabilidad, normativas o tipos de cambio en vivo para tu sesión y exporta los JSON actualizados." if is_es else "Edit prices, permeability, norms, or FX rates live for your session and export updated JSON files.")

    ct1, ct2, ct3 = st.tabs(["Membranas (membranes.json)", "Normativas (norms.json)", "Costos y Monedas (cost_factors.json)"])

    with ct1:
        df_mem_edit = st.data_editor(pd.DataFrame(st.session_state["membranes_raw"]), num_rows="dynamic", use_container_width=True)
        c_m1, c_m2 = st.columns(2)
        if c_m1.button("Aplicar cambios de membranas" if is_es else "Apply Membrane Changes"):
            st.session_state["membranes_raw"] = df_mem_edit.to_dict(orient="records")
            st.success("Catálogo de membranas actualizado en sesión." if is_es else "Membrane catalog updated in session.")
        c_m2.download_button(
            "Descargar membranes.json",
            data=json.dumps(df_mem_edit.to_dict(orient="records"), indent=2, ensure_ascii=False),
            file_name="membranes.json",
            mime="application/json",
        )

    with ct2:
        norm_json_str = st.text_area("norms.json", value=json.dumps(st.session_state["norms_catalog"], indent=2, ensure_ascii=False), height=360)
        cn1, cn2 = st.columns(2)
        if cn1.button("Aplicar norms.json" if is_es else "Apply norms.json"):
            try:
                st.session_state["norms_catalog"] = json.loads(norm_json_str)
                st.success("Normativas actualizadas." if is_es else "Norms updated.")
            except json.JSONDecodeError as e:
                st.error(f"JSON error: {e}")
        cn2.download_button("Descargar norms.json", data=norm_json_str, file_name="norms.json", mime="application/json")

    with ct3:
        cf_json_str = st.text_area("cost_factors.json", value=json.dumps(st.session_state["cost_factors"], indent=2, ensure_ascii=False), height=360)
        cc1, cc2 = st.columns(2)
        if cc1.button("Aplicar cost_factors.json" if is_es else "Apply cost_factors.json"):
            try:
                st.session_state["cost_factors"] = json.loads(cf_json_str)
                st.success("Factores de costo actualizados." if is_es else "Cost factors updated.")
            except json.JSONDecodeError as e:
                st.error(f"JSON error: {e}")
        cc2.download_button("Descargar cost_factors.json", data=cf_json_str, file_name="cost_factors.json", mime="application/json")
