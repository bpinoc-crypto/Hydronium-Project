"""
Hydronium v1.0 - Brand-Agnostic BWRO Conceptual Engineering & Feasibility Engine
"""
from .i18n import SUPPORTED_LANGUAGES, tr
from .catalog import (
    MembraneSpec,
    load_membranes,
    get_membrane_by_id,
    load_norms,
    load_cost_factors,
    flow_to_m3h,
    flow_from_m3h,
    flow_unit_label,
    pressure_from_bar,
    pressure_unit_label,
    temp_to_c,
    temp_from_c,
    temp_unit_label,
    flux_from_lmh,
    flux_unit_label,
    format_currency,
)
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
from .etl_geo import (
    ingest_lab_dataframe,
    read_tabular_file,
    rescue_piezometry_datum,
)
from .hydraulics_energy import (
    SOURCE_FLUX_LMH,
    DesignConfig,
    PlantDesignResult,
    compute_tcf,
    solve_safe_recovery,
    simulate_ro_plant,
)
from .economics import (
    BOMItem,
    EconomicsResult,
    estimate_plant_economics,
)
from .reporting import (
    export_design_to_excel,
    export_batch_to_excel,
    generate_whitelabel_pdf,
)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "SUPPORTED_LANGUAGES",
    "tr",
    "MembraneSpec",
    "load_membranes",
    "get_membrane_by_id",
    "load_norms",
    "load_cost_factors",
    "flow_to_m3h",
    "flow_from_m3h",
    "flow_unit_label",
    "pressure_from_bar",
    "pressure_unit_label",
    "temp_to_c",
    "temp_from_c",
    "temp_unit_label",
    "flux_from_lmh",
    "flux_unit_label",
    "format_currency",
    "WaterSample",
    "IonBalanceResult",
    "ScalingMetrics",
    "compute_ion_balance",
    "compute_ionic_osmotic_pressure_bar",
    "compute_scaling_at_recovery",
    "compute_boron_rejection_and_permeate",
    "evaluate_norm_compliance",
    "generate_expert_alerts",
    "ingest_lab_dataframe",
    "read_tabular_file",
    "rescue_piezometry_datum",
    "SOURCE_FLUX_LMH",
    "DesignConfig",
    "PlantDesignResult",
    "compute_tcf",
    "solve_safe_recovery",
    "simulate_ro_plant",
    "BOMItem",
    "EconomicsResult",
    "estimate_plant_economics",
    "export_design_to_excel",
    "export_batch_to_excel",
    "generate_whitelabel_pdf",
]
