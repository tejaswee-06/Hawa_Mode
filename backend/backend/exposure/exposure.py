"""Route exposure mathematics.

Concentration-time exposure index (masterplan section 9B):

    E = sum_e ( C_e x t_e )      C_e in µg/m³, t_e in HOURS  ->  E in µg·h/m³

This is a comparative exposure index. It is NOT an absorbed or inhaled dose and
NOT a medical risk estimate. No ventilation-rate (inhaled-mass) estimate is
produced because no defensible mode-specific ventilation rate is configured
(masterplan 9C allows showing the index instead).

Merged from Tejaswee's `exposure/route_exposure.py` (geometry, Leaflet
positions, coverage) and Rahul's `exposure/exposure_calculator.py` (µg·h/m³,
coverage by length/time, time-dependent walk).
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np

from ..contracts.schemas import QUALITY_FALLBACK, QUALITY_VALID
from ..geospatial.graph_loader import RoadGraph
from .environment import EdgeEnvironment

EXPOSURE_UNIT = "µg·h/m³"
EXPOSURE_LABEL = "estimated concentration-time exposure index (comparative; not an absorbed dose or medical risk)"


def edge_exposure_index(c_ug_m3: float, t_s: float) -> float:
    if c_ug_m3 is None or t_s is None or math.isnan(c_ug_m3) or math.isnan(t_s) or c_ug_m3 < 0 or t_s < 0:
        raise ValueError("concentration and time must be non-negative numbers")
    return c_ug_m3 * (t_s / 3600.0)


def route_geometry(graph: RoadGraph, edge_path: list[int]) -> list[list[float]]:
    coords: list[list[float]] = []
    for e in edge_path:
        seg = graph.geometry[e]
        if coords and coords[-1] == seg[0]:
            coords.extend(seg[1:])
        else:
            coords.extend(seg)
    return coords


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def evaluate_route(graph: RoadGraph, edge_path: list[int], departure_epoch: float,
                   env: EdgeEnvironment | None, *, frozen_concentration: np.ndarray | None = None,
                   include_segments: bool = False) -> dict:
    """Evaluate a fixed path.

    * time-dependent exposure: PM2.5 looked up at each edge's ESTIMATED ENTRY TIME
      (departure + cumulative modelled travel time), interpolated between hours.
    * frozen-snapshot exposure: the objective the cleanest A* minimised
      (all edges at the departure-time snapshot), when `frozen_concentration` given.
    """
    e = np.array(edge_path, dtype=np.int64)
    distance = float(graph.length_m[e].sum()) if e.size else 0.0
    duration = float(graph.travel_time_s[e].sum()) if e.size else 0.0
    out: dict = {
        "distance_m": distance,
        "distance_km": distance / 1000.0,
        "duration_s": duration,
        "duration_min": duration / 60.0,
        "edge_count": int(e.size),
        "road_class_mix_m": {},
        "road_class_fallback_edges": int(sum(1 for i in edge_path if "road_class_fallback" in graph.flags[i])),
    }
    mix: dict[str, float] = {}
    for i in edge_path:
        mix[graph.road_class[i]] = mix.get(graph.road_class[i], 0.0) + float(graph.length_m[i])
    out["road_class_mix_m"] = {k: round(v, 1) for k, v in sorted(mix.items(), key=lambda kv: -kv[1])}

    if frozen_concentration is not None and e.size:
        out["exposure_frozen_snapshot_ug_h_m3"] = float((frozen_concentration[e] * graph.travel_time_s[e]).sum() / 3600.0)
    else:
        out["exposure_frozen_snapshot_ug_h_m3"] = None

    if env is None:
        out.update({"exposure_index_ug_h_m3": None, "mean_pm25_ug_m3": None, "coverage_time_fraction": 0.0,
                    "coverage_length_fraction": 0.0, "fallback_edges": 0, "missing_edges": int(e.size),
                    "exposure_status": "unavailable"})
        if include_segments:
            out["segments"] = []
        return out

    t = float(departure_epoch)
    total_exp = 0.0
    cov_t = cov_l = 0.0
    fallback = missing = 0
    segments = []
    complete = True
    for i in edge_path:
        tt = float(graph.travel_time_s[i])
        c, flag = env.edge_concentration_at(i, t)
        if c is None:
            missing += 1
            complete = False
        else:
            total_exp += c * tt / 3600.0
            if flag == QUALITY_VALID:
                cov_t += tt
                cov_l += float(graph.length_m[i])
            elif flag == QUALITY_FALLBACK:
                fallback += 1
        if include_segments:
            segments.append({
                "edge_id": graph.edge_id[i], "entry_time_utc": _iso(t), "travel_time_s": round(tt, 2),
                "length_m": round(float(graph.length_m[i]), 2), "highway": graph.highway[i],
                "road_class": graph.road_class[i], "road_multiplier": float(graph.road_multiplier[i]),
                "pm25_edge_ug_m3": None if c is None else round(c, 3), "quality_flag": flag,
                "road_name": graph.name[i] or None,
                # [lat, lon] pairs of this edge, so the map can colour the route segment by segment
                "positions": [[round(lat, 6), round(lon, 6)] for lon, lat in graph.geometry[i]],
            })
        t += tt
    out["exposure_index_ug_h_m3"] = total_exp if complete else None
    out["mean_pm25_ug_m3"] = (total_exp / (duration / 3600.0)) if (complete and duration > 0) else None
    out["coverage_time_fraction"] = cov_t / duration if duration > 0 else 1.0
    out["coverage_length_fraction"] = cov_l / distance if distance > 0 else 1.0
    out["fallback_edges"] = fallback
    out["missing_edges"] = missing
    out["arrival_time_utc"] = _iso(departure_epoch + duration)
    if not complete:
        out["exposure_status"] = "unavailable"
    elif fallback:
        out["exposure_status"] = "partial"
    else:
        out["exposure_status"] = "complete"
    if include_segments:
        out["segments"] = segments
    return out
