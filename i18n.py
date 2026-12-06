"""
Hydronium v1.0 - Internationalization (i18n) Module
Complete Spanish (es) and English (en) dictionary for UI, engineering engine,
alerts, BOM items, Excel exports, and White-Label PDF reports.
"""
from typing import Dict

SUPPORTED_LANGUAGES = {"es": "Español", "en": "English"}

TRANSLATIONS: Dict[str, Dict[str, str]] = {
    # --- Brand & App Header ---
    "app_title": {
        "es": "Hydronium — Ingeniería Conceptual & Viabilidad BWRO",
        "en": "Hydronium — Conceptual Engineering & BWRO Feasibility",
    },
    "app_subtitle": {
        "es": "Copiloto técnico-comercial de diseño de Ósmosis Inversa, screening multi-pozo y estimación CAPEX/OPEX (AACE Clase 4)",
        "en": "Technical-commercial Reverse Osmosis design copilot, multi-well screening, and AACE Class 4 CAPEX/OPEX estimator",
    },
    "version_badge": {
        "es": "Hydronium Engine v1.0 | Independiente de marca",
        "en": "Hydronium Engine v1.0 | Brand-Agnostic",
    },

    # --- Sidebar & Settings ---
    "sidebar_config": {"es": "Configuración Global", "en": "Global Settings"},
    "language_label": {"es": "Idioma / Language", "en": "Language / Idioma"},
    "units_label": {"es": "Sistema de Unidades", "en": "Unit System"},
    "units_metric": {"es": "Métrico (m³/h, bar, °C)", "en": "Metric (m³/h, bar, °C)"},
    "units_imperial": {"es": "Imperial (GPM, psi, °F)", "en": "Imperial (GPM, psi, °F)"},
    "profile_label": {"es": "Perfil de Nivelación", "en": "Design Profile"},
    "profile_standard": {"es": "Estándar (Equilibrado)", "en": "Standard (Balanced)"},
    "profile_conservative": {"es": "Conservador (Industrial / Seguro)", "en": "Conservative (Industrial / Safe)"},
    "profile_custom": {"es": "Personalizado (Ingeniero)", "en": "Custom (Engineer)"},
    "norm_label": {"es": "Normativa / Uso Objetivo", "en": "Target Standard / Use"},
    "currency_label": {"es": "Moneda", "en": "Currency"},
    "elec_tariff_label": {"es": "Tarifa eléctrica (USD/kWh)", "en": "Electricity tariff (USD/kWh)"},
    "material_label": {"es": "Material de tuberías y alta presión", "en": "Piping & High-Pressure Material"},
    "whitelabel_header": {"es": "Marca Blanca (Reportes PDF)", "en": "White-Label (PDF Reports)"},
    "company_name_label": {"es": "Nombre de empresa", "en": "Company Name"},
    "company_contact_label": {"es": "Contacto / Web / Correo", "en": "Contact / Web / Email"},
    "client_name_label": {"es": "Nombre del cliente / Proyecto", "en": "Client / Project Name"},
    "commercial_margin_label": {"es": "Margen comercial (%)", "en": "Commercial Margin (%)"},
    "logo_upload_label": {"es": "Logo personalizado (PNG/JPG)", "en": "Custom Logo (PNG/JPG)"},

    # --- Main Navigation Tabs ---
    "tab_single": {"es": "1. Diseñador de Planta (1 Pozo)", "en": "1. Plant Designer (Single Well)"},
    "tab_batch": {"es": "2. Screening Multi-Pozo (Batch)", "en": "2. Multi-Well Screening (Batch)"},
    "tab_compare": {"es": "3. Comparador Multimarca", "en": "3. Multi-Brand Benchmarker"},
    "tab_catalog": {"es": "4. Catálogo & Factores", "en": "4. Catalog & Cost Factors"},

    # --- Input Modes & Parameters ---
    "input_mode_label": {"es": "Modo de captura de agua", "en": "Water Input Mode"},
    "mode_quick": {"es": "Modo Rápido (TDS / CE)", "en": "Quick Mode (TDS / EC)"},
    "mode_lab": {"es": "Modo Laboratorio (Iones Completos)", "en": "Lab Mode (Full Ion Analysis)"},
    "flow_target_label": {"es": "Caudal de Permeado Objetivo", "en": "Target Permeate Flow"},
    "well_depth_label": {"es": "Profundidad Estática de Pozo (m)", "en": "Static Well Depth (m)"},
    "drawdown_label": {"es": "Abatimiento + Pérdidas pozo (m)", "en": "Drawdown + Well Losses (m)"},
    "temp_design_label": {"es": "Temperatura de diseño", "en": "Design Temperature"},
    "seasonal_toggle": {"es": "Evaluar Trampa Estacional (Invierno vs. Verano)", "en": "Evaluate Seasonal Trap (Winter vs. Summer)"},
    "temp_min_label": {"es": "T mín. Invierno (dimensiona bomba)", "en": "Min Temp Winter (pump sizing)"},
    "temp_max_label": {"es": "T máx. Verano (calidad permeado/Boro)", "en": "Max Temp Summer (permeate/Boron)"},
    "source_type_label": {"es": "Fuente de agua / SDI esperado", "en": "Water Source / Expected SDI"},
    "membrane_select_label": {"es": "Elemento de Membrana", "en": "Membrane Element"},
    "use_antiscalant_label": {"es": "Dosificar antiincrustante moderno", "en": "Dose Modern Antiscalant"},
    "evaluate_erd_label": {"es": "Evaluar Recuperador de Energía (ERD)", "en": "Evaluate Energy Recovery Device (ERD)"},
    "well_id_label": {"es": "Identificador de Pozo / Estación", "en": "Well / Station ID"},

    # --- KPI & Output Labels ---
    "kpi_recovery": {"es": "Recuperación Segura (Y)", "en": "Safe Recovery (Y)"},
    "kpi_feed_flow": {"es": "Caudal Alimentación", "en": "Feed Flow"},
    "kpi_reject_flow": {"es": "Caudal Rechazo (Salmuera)", "en": "Reject Flow (Brine)"},
    "kpi_feed_pressure": {"es": "Presión Alimentación", "en": "Feed Pressure"},
    "kpi_sec_total": {"es": "SEC Total Real", "en": "True Total SEC"},
    "kpi_sec_ro": {"es": "SEC Solo RO (c/ERD)", "en": "RO-Only SEC (w/ ERD)"},
    "kpi_capex": {"es": "CAPEX Estimado (Clase 4)", "en": "Estimated CAPEX (Class 4)"},
    "kpi_sell_price": {"es": "Precio Venta Sugerido", "en": "Suggested Selling Price"},
    "kpi_opex_m3": {"es": "OPEX Operativo", "en": "Operating OPEX"},
    "kpi_lcow": {"es": "Costo Nivelado (LCOW)", "en": "Levelized Cost (LCOW)"},
    "kpi_permeate_tds": {"es": "TDS Permeado", "en": "Permeate TDS"},
    "kpi_permeate_boron": {"es": "Boro Permeado", "en": "Permeate Boron"},
    "kpi_elements": {"es": "Membranas / Tubos", "en": "Elements / Vessels"},
    "kpi_cbe": {"es": "Balance Iónico (CBE)", "en": "Ion Balance (CBE)"},
    "kpi_limiting": {"es": "Factor Limitante", "en": "Limiting Factor"},

    # --- Status / Traffic Light ---
    "status_green": {"es": "VERDE — Diseño Estándar Viable", "en": "GREEN — Standard Viable Design"},
    "status_amber": {"es": "ÁMBAR — Requiere Pretratamiento / Ajuste Químico", "en": "AMBER — Requires Pretreatment / Chemical Adjustment"},
    "status_red": {"es": "ROJO — Caso Extremo / Requiere Ingeniería de Detalle", "en": "RED — Extreme Case / Detailed Engineering Required"},

    # --- Limiting Factors ---
    "lim_hydraulic": {"es": "Tope Hidráulico Estándar", "en": "Standard Hydraulic Cap"},
    "lim_sio2": {"es": "Sílice Amorfa (SiO2)", "en": "Amorphous Silica (SiO2)"},
    "lim_caso4": {"es": "Sulfato de Calcio / Yeso (CaSO4)", "en": "Calcium Sulfate / Gypsum (CaSO4)"},
    "lim_srso4": {"es": "Sulfato de Estroncio (SrSO4)", "en": "Strontium Sulfate (SrSO4)"},
    "lim_baso4": {"es": "Sulfato de Bario / Barita (BaSO4)", "en": "Barium Sulfate / Barite (BaSO4)"},
    "lim_lsi": {"es": "Carbonato de Calcio (LSI)", "en": "Calcium Carbonate (LSI)"},
    "lim_extreme": {"es": "Incrustación Extrema (> Límite)", "en": "Extreme Scaling (> Limit)"},

    # --- Technology Trains ---
    "train_a": {"es": "Tren A: BWRO Baja Presión + Remineralización/Blending", "en": "Train A: Low-Pressure BWRO + Remineralization/Blending"},
    "train_b": {"es": "Tren B: BWRO 2 Etapas + Antiincrustante (+ ERD evaluado)", "en": "Train B: 2-Stage BWRO + Antiscalant (+ ERD evaluated)"},
    "train_c": {"es": "Tren C: BWRO Alta Presión / SWRO + ERD Obligatorio", "en": "Train C: High-Pressure BWRO / SWRO + Mandatory ERD"},
    "mod_boron_2nd": {"es": "+ 2.º Paso Alcalino / Resina Selectiva de Boro", "en": "+ Alkaline 2nd Pass / Boron-Selective Resin"},
    "mod_as_ox": {"es": "+ Pre-oxidación As(III)->As(V)", "en": "+ As(III)->As(V) Pre-Oxidation"},
    "mod_fe_cat": {"es": "+ Oxidación y Filtración Catalítica Fe/Mn", "en": "+ Fe/Mn Oxidation & Catalytic Filtration"},
    "mod_neut": {"es": "+ Neutralización Previa (pH Extremo)", "en": "+ Pre-Neutralization (Extreme pH)"},
    "mod_cl2": {"es": "+ Decloración (Carbón Activado / SBS)", "en": "+ Dechlorination (Activated Carbon / SBS)"},

    # --- Alerts & Messages ---
    "alert_cbe_warn": {
        "es": "Error de balance iónico (CBE) entre 5% y 10%: revisar reporte de laboratorio.",
        "en": "Ion balance error (CBE) between 5% and 10%: review laboratory report.",
    },
    "alert_cbe_crit": {
        "es": "Error de balance iónico (CBE) > 10%: análisis hidroquímico inconsistente o muestra ácida extrema.",
        "en": "Ion balance error (CBE) > 10%: inconsistent hydrochemical analysis or extreme acidic sample.",
    },
    "alert_missing_sio2": {
        "es": "Sin dato de Sílice (SiO2): el cálculo de recuperación tiene riesgo ciego de incrustación silícea.",
        "en": "Missing Silica (SiO2) data: recovery calculation has blind silica scaling risk.",
    },
    "alert_missing_ba": {
        "es": "Sin dato de Bario (Ba): no se pudo verificar saturación de Barita (BaSO4).",
        "en": "Missing Barium (Ba) data: Barite (BaSO4) saturation could not be verified.",
    },
    "alert_missing_fe": {
        "es": "Sin dato de Hierro/Aluminio/Manganeso: validar ensuciamiento metálico antes de ofertar.",
        "en": "Missing Iron/Aluminum/Manganese data: verify metallic fouling before quoting.",
    },
    "alert_cl2": {
        "es": "Cloro libre >= 0.1 mg/L: daño irreversible en poliamida. Se requiere carbón activado o SBS (3 mg SBS / mg Cl2).",
        "en": "Free chlorine >= 0.1 mg/L: irreversible polyamide damage. Activated carbon or SBS required (3 mg SBS / mg Cl2).",
    },
    "alert_ph_acid": {
        "es": "pH < 5.0 detectado: riesgo severo de corrosión. Neutralización previa obligatoria antes del skid RO.",
        "en": "pH < 5.0 detected: severe corrosion risk. Mandatory pre-neutralization required prior to RO skid.",
    },
    "alert_fe_high": {
        "es": "Hierro/Manganeso/Aluminio > 0.05 mg/L: riesgo de ensuciamiento rápido y formación de aluminosilicatos.",
        "en": "Iron/Manganese/Aluminum > 0.05 mg/L: rapid fouling and insoluble aluminosilicate formation risk.",
    },
    "alert_as_high": {
        "es": "Arsénico > 0.010 mg/L: se requiere pre-oxidación para asegurar As(V) y lograr rechazo > 96%.",
        "en": "Arsenic > 0.010 mg/L: pre-oxidation required to ensure As(V) species and achieve > 96% rejection.",
    },
    "alert_boron_fail": {
        "es": "Boro en permeado excede la norma objetivo: incorporar 2.º paso alcalino (pH ~10) o resina selectiva.",
        "en": "Permeate Boron exceeds target norm: add alkaline 2nd pass (pH ~10) or boron-selective resin.",
    },
    "alert_tds_high": {
        "es": "Salinidad > 6,000 mg/L: excede rango BWRO estándar; evaluar carcasas alta presión / membranas SWRO y acero Dúplex.",
        "en": "Salinity > 6,000 mg/L: exceeds standard BWRO envelope; evaluate high-pressure vessels / SWRO membranes and Duplex steel.",
    },
    "alert_sdi_high": {
        "es": "SDI > 4.0 o turbidez elevada: se recomienda ultrafiltración (UF) previa o reducir el flux de diseño.",
        "en": "SDI > 4.0 or high turbidity: upstream ultrafiltration (UF) or lower design flux is recommended.",
    },
    "alert_baso4_crit": {
        "es": "Barita (BaSO4) muy elevada en rechazo: el ácido no la disuelve; verificar antiincrustante específico para sulfatos.",
        "en": "Very high Barite (BaSO4) in reject: acid will not dissolve it; verify sulfate-specific antiscalant.",
    },
    "alert_sio2_crit": {
        "es": "Sílice en rechazo cercana o superior al techo operativo: recuperación recortada automáticamente.",
        "en": "Reject silica near or above operating ceiling: recovery automatically curtailed.",
    },

    # --- Batch & Geodetic Rescue ---
    "batch_upload_lab": {
        "es": "Subir Excel o CSV de Laboratorio (pozos múltiples)",
        "en": "Upload Laboratory Excel or CSV (multiple wells)",
    },
    "batch_upload_piezo": {
        "es": "(Opcional) Subir Excel de Piezometría / Profundidades (con rescate PSAD56 ↔ WGS84)",
        "en": "(Optional) Upload Piezometry / Well Depth Excel (with PSAD56 ↔ WGS84 rescue)",
    },
    "batch_demo_btn": {
        "es": "Cargar Dataset Demo (Pozos Costero-Volcánicos + Rescate PSAD56)",
        "en": "Load Demo Dataset (Coastal-Volcanic Wells + PSAD56 Rescue)",
    },
    "batch_flow_per_well": {
        "es": "Caudal permeado base por pozo (m³/h)",
        "en": "Base permeate flow per well (m³/h)",
    },
    "batch_default_depth": {
        "es": "Profundidad por defecto si falta dato (m)",
        "en": "Default well depth if missing (m)",
    },

    # --- Report / Export Sections ---
    "btn_download_excel": {"es": "Descargar Memoria Auditable (.xlsx)", "en": "Download Auditable Workbook (.xlsx)"},
    "btn_download_pdf": {"es": "Descargar Ficha Técnica y Cotización (.pdf)", "en": "Download Technical Sheet & Proposal (.pdf)"},
    "pdf_title": {"es": "PROPUESTA TÉCNICO-ECONÓMICA DE PRE-DIMENSIONAMIENTO RO", "en": "REVERSE OSMOSIS CONCEPTUAL DESIGN & PROPOSAL"},
    "pdf_sec_summary": {"es": "1. Resumen Ejecutivo y KPIs de Diseño", "en": "1. Executive Summary & Design KPIs"},
    "pdf_sec_water": {"es": "2. Calidad de Agua, Balance Iónico y Riesgo de Incrustación", "en": "2. Water Quality, Ion Balance & Scaling Risk"},
    "pdf_sec_hydraulics": {"es": "3. Arquitectura Hidráulica, Membranas y Energía (SEC Completo)", "en": "3. Hydraulic Architecture, Membranes & Energy (Full SEC)"},
    "pdf_sec_norms": {"es": "4. Validación Normativa del Permeado y Alertas de Proceso", "en": "4. Permeate Regulatory Compliance & Process Alerts"},
    "pdf_sec_economics": {"es": "5. Lista de Materiales (BOM), CAPEX (AACE Clase 4) y OPEX", "en": "5. Bill of Materials (BOM), CAPEX (AACE Class 4) & OPEX"},
    "pdf_disclaimer": {
        "es": "AVISO TÉCNICO: Este documento corresponde a un pre-dimensionamiento conceptual (AACE Clase 4, rango -20% / +30%) generado por Hydronium v1.0. No sustituye la ingeniería de detalle, pruebas piloto ni garantías contractuales de proceso del fabricante de membranas.",
        "en": "TECHNICAL DISCLAIMER: This document is a conceptual pre-sizing estimate (AACE Class 4, range -20% / +30%) generated by Hydronium v1.0. It does not replace detailed engineering, pilot testing, or contractual process warranties from the membrane manufacturer.",
    },

    # --- BOM Line Items ---
    "bom_feed_pump": {"es": "Bomba de alimentación / Booster (acero inoxidable)", "en": "Feed / Booster Pump (stainless steel)"},
    "bom_multimedia": {"es": "Filtro Multimedia automático (arena/antracita)", "en": "Automatic Multimedia Filter (sand/anthracite)"},
    "bom_fe_cat": {"es": "Filtro Catalítico / Oxidación para remoción de Fe/Mn", "en": "Catalytic Oxidation Filter for Fe/Mn Removal"},
    "bom_dechlor": {"es": "Sistema de decloración (Carbón activado / Dosificación SBS)", "en": "Dechlorination System (Activated Carbon / SBS Dosing)"},
    "bom_as_ox": {"es": "Estación de pre-oxidación para Arsénico As(III)->As(V)", "en": "Pre-Oxidation Dosing Station for Arsenic As(III)->As(V)"},
    "bom_neut": {"es": "Estación de neutralización previa de pH (álcali/ácido)", "en": "Pre-Neutralization pH Correction Station (alkali/acid)"},
    "bom_antiscalant": {"es": "Estación de dosificación de antiincrustante", "en": "Antiscalant Dosing Station"},
    "bom_cartridge": {"es": "Portafiltro de cartuchos de seguridad 5 micras", "en": "5-Micron Safety Cartridge Filter Housing"},
    "bom_hp_pump": {"es": "Bomba multietapa de Alta Presión RO + Variador (VFD)", "en": "Multistage High-Pressure RO Pump + VFD"},
    "bom_vessels": {"es": "Tubos de presión FRP (Portamembranas)", "en": "FRP Pressure Vessels (Membrane Housings)"},
    "bom_membranes": {"es": "Elementos de membrana RO", "en": "RO Membrane Elements"},
    "bom_erd": {"es": "Recuperador de Energía Hidráulico (Turbocargador ERD)", "en": "Hydraulic Energy Recovery Device (ERD Turbocharger)"},
    "bom_boron": {"es": "Módulo de pulido de Boro (2.º paso alcalino / Resina selectiva)", "en": "Boron Polishing Module (Alkaline 2nd Pass / Selective Resin)"},
    "bom_cip": {"es": "Sistema de limpieza química (Skid CIP con tanque y bomba)", "en": "Chemical Cleaning System (CIP Skid with Tank & Pump)"},
    "bom_remin": {"es": "Post-tratamiento: Remineralización / Ajuste de pH final", "en": "Post-Treatment: Remineralization / Final pH Adjustment"},
}


def tr(key: str, lang: str = "es") -> str:
    """Translate a key to 'es' or 'en', falling back cleanly to the key itself."""
    lang_clean = lang if lang in SUPPORTED_LANGUAGES else "es"
    entry = TRANSLATIONS.get(key)
    if entry is None:
        return key
    return entry.get(lang_clean, entry.get("es", key))
