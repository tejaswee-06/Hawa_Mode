"""Route geometry and transparent concentration-time exposure metrics."""
from __future__ import annotations

from typing import Any, Hashable
import math
import networkx as nx


def _edge_coordinates(
    graph: nx.DiGraph, u: Hashable, v: Hashable, attrs: dict[str, Any]
) -> list[list[float]]:
    geometry = attrs.get("geometry")
    if geometry:
        try:
            coords = [[float(point[0]), float(point[1])] for point in geometry]
            if len(coords) >= 2:
                return coords
        except (TypeError, ValueError, IndexError):
            pass
    return [
        [float(graph.nodes[u]["x"]), float(graph.nodes[u]["y"])],
        [float(graph.nodes[v]["x"]), float(graph.nodes[v]["y"])],
    ]


def summarize_route(graph: nx.DiGraph, path_result: dict[str, Any], *, weight: str) -> dict[str, Any]:
    """Summarize a path from its selected objective graph.

    exposure_index uses µg·min/m³ and average PM2.5 is time-weighted. This is
    not a personal inhaled dose or a health-risk estimate.
    """
    nodes = path_result["nodes"]
    total_distance_m = 0.0
    total_duration_s = 0.0
    exposure_index = 0.0
    covered_distance_m = 0.0
    route_coordinates: list[list[float]] = []
    edge_count = max(0, len(nodes) - 1)

    for u, v in zip(nodes, nodes[1:]):
        attrs = graph.get_edge_data(u, v)
        if attrs is None:
            raise ValueError(f"Path contains missing edge {u}->{v}.")
        length_m = float(attrs["length_m"])
        duration_s = float(attrs["travel_time_s"])
        pm25 = float(attrs["pm25_edge"])
        exposure_cost = float(attrs.get("exposure_cost", pm25 * duration_s / 60.0))
        if any(not math.isfinite(value) or value < 0 for value in (length_m, duration_s, pm25, exposure_cost)):
            raise ValueError(f"Path edge {u}->{v} contains invalid metric values.")

        total_distance_m += length_m
        total_duration_s += duration_s
        exposure_index += exposure_cost
        if attrs.get("data_quality") not in {"missing", "stale", "fallback_missing"}:
            covered_distance_m += length_m

        segment = _edge_coordinates(graph, u, v, attrs)
        if route_coordinates and segment and route_coordinates[-1] == segment[0]:
            route_coordinates.extend(segment[1:])
        else:
            route_coordinates.extend(segment)

    duration_min = total_duration_s / 60.0
    avg_pm25 = exposure_index / duration_min if duration_min > 0 else 0.0
    coverage = (covered_distance_m / total_distance_m * 100.0) if total_distance_m > 0 else 100.0

    return {
        "nodes": [str(node) for node in nodes],
        "geometry": {"type": "LineString", "coordinates": route_coordinates},
        # React-Leaflet Polyline expects [latitude, longitude], unlike GeoJSON.
        "leaflet_positions": [[lat, lon] for lon, lat in route_coordinates],
        "distance_m": total_distance_m,
        "duration_s": total_duration_s,
        "duration_min": duration_min,
        "average_pm25_ug_m3": avg_pm25,
        "exposure_index_ug_min_m3": exposure_index,
        "coverage_percent": coverage,
        "edge_count": edge_count,
        "nodes_expanded": int(path_result["nodes_expanded"]),
        "objective_cost": float(path_result["cost"]),
    }
