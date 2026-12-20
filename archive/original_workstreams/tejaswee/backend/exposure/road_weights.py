"""Road-class assumptions and conversion from a raw OSM edge to model costs."""
from __future__ import annotations

from typing import Any, Mapping
import math

# Project heuristics agreed for the MVP. These are not measured emission factors.
ROAD_CLASS_RULES: dict[str, tuple[float, float, str]] = {
    "trunk": (1.40, 30.0, "arterial"),
    "primary": (1.40, 30.0, "arterial"),
    "secondary": (1.15, 24.0, "collector"),
    "tertiary": (0.95, 20.0, "connector"),
    "residential": (0.75, 16.0, "local"),
    "living_street": (0.75, 16.0, "local"),
}

# OSM *_link classes inherit their parent road class assumptions.
_LINK_PARENT = {
    "trunk_link": "trunk",
    "primary_link": "primary",
    "secondary_link": "secondary",
    "tertiary_link": "tertiary",
}

UNKNOWN_ROAD_FALLBACK = (1.00, 18.0, "fallback")


def normalize_highway(value: Any) -> str:
    """Normalize OSM highway value; for lists, use the first known class."""
    if isinstance(value, (list, tuple, set)):
        values = [str(item).strip().lower() for item in value if item is not None]
        for item in values:
            if item in ROAD_CLASS_RULES or item in _LINK_PARENT:
                return item
        return values[0] if values else "unknown"
    return str(value or "unknown").strip().lower()


def classify_road(highway: Any) -> tuple[float, float, str, str]:
    """Return (multiplier, speed_kph, category, normalized OSM tag)."""
    normalized = normalize_highway(highway)
    base_class = _LINK_PARENT.get(normalized, normalized)
    if base_class in ROAD_CLASS_RULES:
        multiplier, speed, category = ROAD_CLASS_RULES[base_class]
        return multiplier, speed, category, normalized
    multiplier, speed, category = UNKNOWN_ROAD_FALLBACK
    return multiplier, speed, category, normalized


def calculate_edge_weights(edge: Mapping[str, Any], pm25_base: float) -> dict[str, Any]:
    """Return transparent, unit-consistent weights for one road edge."""
    length_m = float(edge.get("length_m", edge.get("length", 0.0)))
    concentration = float(pm25_base)
    if not math.isfinite(length_m) or length_m <= 0:
        raise ValueError("Road edge length must be a positive finite number.")
    if not math.isfinite(concentration) or concentration < 0:
        raise ValueError("PM2.5 concentration must be a finite non-negative number.")

    multiplier, speed_kph, category, normalized = classify_road(edge.get("highway"))
    speed_mps = speed_kph / 3.6
    travel_time_s = length_m / speed_mps
    edge_concentration = concentration * multiplier
    exposure_cost = edge_concentration * (travel_time_s / 60.0)  # µg·min/m³

    return {
        "road_class": category,
        "highway_normalized": normalized,
        "road_multiplier": multiplier,
        "speed_kph": speed_kph,
        "travel_time_s": travel_time_s,
        "pm25_base": concentration,
        "pm25_edge": edge_concentration,
        "exposure_cost": exposure_cost,
        "length_m": length_m,
        "data_quality": "heuristic_fallback" if category == "fallback" else "modelled",
    }
