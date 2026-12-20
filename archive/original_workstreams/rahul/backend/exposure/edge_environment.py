"""Attach normalized environmental records to graph edges: IDW background x road multiplier.

PM2.5_edge = PM2.5_base x road_multiplier. Anchors are NOT independent roadside sensors (45 km model grid);
IDW over anchors just carries the regional background. Missing/invalid/stale anchors are excluded; if none usable,
the edge stays unassigned (NaN) and is flagged - never zero."""
from __future__ import annotations

import math

import networkx as nx

from ..config import SPATIAL_LIMITATION_FLAG
from ..geospatial.graph_validation import haversine_m
from .exposure_calculator import edge_exposure_index


def usable_anchor_values(records: list[dict], valid_time: str) -> list[tuple[float, float, float, str]]:
    out = []
    for r in records:
        if r["valid_time"] == valid_time and r["quality_flag"] == "valid" and r["pm2_5_ug_m3"] is not None:
            out.append((r["latitude"], r["longitude"], r["pm2_5_ug_m3"], r["anchor_id"]))
    return out


def idw(lat: float, lon: float, anchors: list[tuple[float, float, float, str]], power: float = 2.0) -> float | None:
    if not anchors:
        return None
    num = den = 0.0
    for alat, alon, val, _ in anchors:
        d = haversine_m(lat, lon, alat, alon)
        if d < 1.0:
            return val
        w = 1.0 / d ** power
        num += w * val
        den += w
    return num / den


def attach_environment(G: nx.MultiDiGraph, records: list[dict], valid_time: str) -> dict:
    anchors = usable_anchor_values(records, valid_time)
    assigned = missing = 0
    for u, v, k, d in G.edges(keys=True, data=True):
        flags = [f for f in d["data_quality_flag"].split(",") if f and f not in ("pm25_unassigned", "pm25_missing", SPATIAL_LIMITATION_FLAG.replace("-", "_"))]
        mid = d["geometry"].interpolate(0.5, normalized=True)
        base = idw(mid.y, mid.x, anchors)
        if base is None:
            d["pm25_base_ug_m3"] = d["pm25_edge_ug_m3"] = d["exposure_cost"] = float("nan")
            flags.append("pm25_missing")
            missing += 1
        else:
            d["pm25_base_ug_m3"] = base
            d["pm25_edge_ug_m3"] = base * d["road_multiplier"]
            d["exposure_cost"] = edge_exposure_index(d["pm25_edge_ug_m3"], d["travel_time_s"])
            flags.append(SPATIAL_LIMITATION_FLAG.replace("-", "_"))
            assigned += 1
        d["data_quality_flag"] = ",".join(sorted(set(flags)))
    return {"valid_time": valid_time, "anchors_used": [a[3] for a in anchors], "edges_assigned": assigned,
            "edges_missing": missing}


def edge_environment_export(G: nx.MultiDiGraph, valid_time: str, retrieved_at: str, source: str) -> dict:
    """Per-snapshot sidecar keyed by stable edge_id (topology file stays static)."""
    import math as _m
    n = lambda x: None if _m.isnan(x) else x  # noqa: E731
    return {"valid_time": valid_time, "retrieved_at": retrieved_at, "source": source,
            "edges": {d["edge_id"]: {"pm25_base_ug_m3": n(d["pm25_base_ug_m3"]), "pm25_edge_ug_m3": n(d["pm25_edge_ug_m3"]),
                                     "exposure_cost": n(d["exposure_cost"]), "data_quality_flag": d["data_quality_flag"]}
                      for *_, d in G.edges(keys=True, data=True)}}
