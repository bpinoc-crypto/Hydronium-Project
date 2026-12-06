"""
Hydronium v1.0 - Catalog Loader & Unit Conversion Utilities
Loads editable JSON databases (membranes, norms, cost_factors) and provides
lossless Metric <-> Imperial conversions.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
import json


DEFAULT_CATALOG_DIR = Path(__file__).resolve().parent.parent / "data_catalog"


@dataclass
class MembraneSpec:
    id: str
    brand: str
    model: str
    size: str
    type: str
    active_area_m2: float
    nominal_flow_m3d: float
    salt_rejection_pct: float
    boron_rejection_neutral_pct: float
    test_pressure_bar: float
    test_tds_mgL: float
    max_pressure_bar: float
    max_feed_flow_m3h: float
    min_conc_flow_m3h: float
    max_dp_bar: float
    aw_lmh_bar: float
    unit_price_usd: float
    notes: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.brand} {self.model} ({self.size} | {self.type})"


def load_membranes(catalog_dir: Optional[Path] = None) -> List[MembraneSpec]:
    path = (catalog_dir or DEFAULT_CATALOG_DIR) / "membranes.json"
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return [MembraneSpec(**item) for item in raw]


def get_membrane_by_id(membrane_id: str, membranes: Optional[List[MembraneSpec]] = None) -> MembraneSpec:
    items = membranes if membranes is not None else load_membranes()
    for m in items:
        if m.id == membrane_id:
            return m
    return items[0]


def load_norms(catalog_dir: Optional[Path] = None) -> Dict[str, Any]:
    path = (catalog_dir or DEFAULT_CATALOG_DIR) / "norms.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_cost_factors(catalog_dir: Optional[Path] = None) -> Dict[str, Any]:
    path = (catalog_dir or DEFAULT_CATALOG_DIR) / "cost_factors.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------
# Unit Conversion Utilities (Internal Engine = SI / Metric)
# ---------------------------------------------------------
M3H_TO_GPM = 4.4028675
BAR_TO_PSI = 14.5037738
LMH_TO_GFD = 0.5885778
M_TO_FT = 3.2808399


def flow_to_m3h(value: float, unit_system: str) -> float:
    return value / M3H_TO_GPM if unit_system == "imperial" else value


def flow_from_m3h(value_m3h: float, unit_system: str) -> float:
    return value_m3h * M3H_TO_GPM if unit_system == "imperial" else value_m3h


def flow_unit_label(unit_system: str) -> str:
    return "GPM" if unit_system == "imperial" else "m³/h"


def pressure_from_bar(value_bar: float, unit_system: str) -> float:
    return value_bar * BAR_TO_PSI if unit_system == "imperial" else value_bar


def pressure_unit_label(unit_system: str) -> str:
    return "psi" if unit_system == "imperial" else "bar"


def temp_to_c(value: float, unit_system: str) -> float:
    return (value - 32.0) * 5.0 / 9.0 if unit_system == "imperial" else value


def temp_from_c(value_c: float, unit_system: str) -> float:
    return value_c * 9.0 / 5.0 + 32.0 if unit_system == "imperial" else value_c


def temp_unit_label(unit_system: str) -> str:
    return "°F" if unit_system == "imperial" else "°C"


def flux_from_lmh(value_lmh: float, unit_system: str) -> float:
    return value_lmh * LMH_TO_GFD if unit_system == "imperial" else value_lmh


def flux_unit_label(unit_system: str) -> str:
    return "GFD" if unit_system == "imperial" else "LMH"


def format_currency(amount_usd: float, currency_code: str, cost_factors: Dict[str, Any], decimals: int = 0) -> str:
    curr = cost_factors.get("currencies", {}).get(currency_code, {"symbol": "$", "rate_from_usd": 1.0})
    converted = amount_usd * float(curr["rate_from_usd"])
    sym = curr["symbol"]
    return f"{sym} {converted:,.{decimals}f}"
