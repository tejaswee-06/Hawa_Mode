"""Exposure maths. Concentration-time exposure index E = sum(C_i * t_i) [ug.h/m3].
Optional inhaled-mass estimate D = sum(C_i * V * t_min) [ug] ONLY when a defensible constant ventilation V is configured.
These are comparative estimates, NOT absorbed dose and NOT medical risk. Missing concentration is never treated as zero."""
from __future__ import annotations

import math
from typing import Callable, Iterable


def edge_exposure_index(c_ug_m3: float, t_s: float) -> float:
    if c_ug_m3 < 0 or t_s < 0 or math.isnan(c_ug_m3) or math.isnan(t_s):
        raise ValueError("concentration and time must be non-negative numbers")
    return c_ug_m3 * (t_s / 3600.0)


def route_exposure(edges: Iterable[dict], ventilation_m3_per_min: float | None = None) -> dict:
    """edges: dicts with pm25_edge_ug_m3 (None/NaN = missing), travel_time_s, length_m."""
    idx = mass = 0.0
    tot_len = cov_len = tot_t = cov_t = 0.0
    missing: list[str] = []
    for e in edges:
        t, ln = e["travel_time_s"], e.get("length_m", 0.0) or 0.0
        c = e.get("pm25_edge_ug_m3")
        tot_len += ln
        tot_t += t
        if c is None or (isinstance(c, float) and math.isnan(c)):
            missing.append(e.get("edge_id", "?"))
            continue
        idx += edge_exposure_index(c, t)
        if ventilation_m3_per_min is not None:
            mass += c * ventilation_m3_per_min * (t / 60.0)
        cov_len += ln
        cov_t += t
    return {
        "exposure_index_ug_h_m3": idx,
        "inhaled_mass_ug": mass if ventilation_m3_per_min is not None else None,
        "ventilation_m3_per_min": ventilation_m3_per_min,
        "coverage_by_length": cov_len / tot_len if tot_len else 0.0,
        "coverage_by_time": cov_t / tot_t if tot_t else 0.0,
        "partial": bool(missing), "missing_edge_ids": missing,
        "label": "estimated concentration-time exposure index (comparative; not a medical dose)",
    }


def time_dependent_route_exposure(edges: list[dict], concentration_at: Callable[[dict, float], float | None],
                                  departure_offset_s: float = 0.0) -> dict:
    """Walk the route accumulating elapsed time; look up C at each edge's *start* traversal time.
    Frozen-scenario evaluation (do not mutate weights inside A*)."""
    t = departure_offset_s
    rows = []
    for e in edges:
        c = concentration_at(e, t)
        rows.append({**e, "pm25_edge_ug_m3": c})
        t += e["travel_time_s"]
    return route_exposure(rows)
