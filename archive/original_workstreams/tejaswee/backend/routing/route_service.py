"""Orchestrate graph snapping, edge weighting, A* routes and route metrics."""
from __future__ import annotations

import math
from typing import Any, Iterable, Mapping

import networkx as nx

from backend.exposure.idw import estimate_pm25, haversine_m
from backend.exposure.road_weights import calculate_edge_weights
from backend.exposure.route_exposure import summarize_route
from backend.routing.astar import (
    astar_search,
    build_objective_digraph,
    cleanest_heuristic,
    fastest_heuristic,
)


class RouteInputError(ValueError):
    """Raised for invalid route request data."""


def _edge_midpoint(graph: nx.MultiDiGraph, u: Any, v: Any, attrs: Mapping[str, Any]) -> tuple[float, float]:
    """Return the along-polyline (latitude, longitude) midpoint of an edge."""
    geometry = attrs.get("geometry")
    if geometry is not None:
        try:
            points = [(float(point[0]), float(point[1])) for point in geometry]
            if len(points) >= 2:
                # Interpolate the midpoint along the polyline by segment length.
                from backend.exposure.idw import haversine_m
                segment_lengths = [
                    haversine_m(points[i][1], points[i][0], points[i + 1][1], points[i + 1][0])
                    for i in range(len(points) - 1)
                ]
                half_length = sum(segment_lengths) / 2.0
                traversed = 0.0
                for index, segment_length in enumerate(segment_lengths):
                    if traversed + segment_length >= half_length and segment_length > 0:
                        fraction = (half_length - traversed) / segment_length
                        lon1, lat1 = points[index]
                        lon2, lat2 = points[index + 1]
                        return lat1 + fraction * (lat2 - lat1), lon1 + fraction * (lon2 - lon1)
                    traversed += segment_length
                return points[-1][1], points[-1][0]
        except (TypeError, ValueError, IndexError):
            pass
    lon = (float(graph.nodes[u]["x"]) + float(graph.nodes[v]["x"])) / 2.0
    lat = (float(graph.nodes[u]["y"]) + float(graph.nodes[v]["y"])) / 2.0
    return lat, lon


def snap_to_nearest_node(graph: nx.MultiDiGraph, latitude: float, longitude: float) -> Any:
    """Find the nearest node by haversine distance; O(V), suitable for MVP graph."""
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise RouteInputError("Origin/destination coordinates are outside WGS84 bounds.")
    best_node = None
    best_distance = math.inf
    for node, attrs in graph.nodes(data=True):
        distance = haversine_m(latitude, longitude, float(attrs["y"]), float(attrs["x"]))
        if distance < best_distance:
            best_node, best_distance = node, distance
    if best_node is None:
        raise RouteInputError("Road graph has no nodes to snap to.")
    return best_node


def add_environmental_edge_weights(
    graph: nx.MultiDiGraph,
    samples: Iterable[Mapping[str, Any]],
    *,
    idw_power: float = 2.0,
) -> nx.MultiDiGraph:
    """Return a copy of graph with speed, time and PM2.5 costs on every edge."""
    if not graph.is_directed():
        raise RouteInputError("Input graph must be directed.")
    sample_list = list(samples)
    if not sample_list:
        raise RouteInputError("At least one environmental sample is required.")
    weighted = graph.copy()
    for u, v, key, attrs in weighted.edges(keys=True, data=True):
        lat, lon = _edge_midpoint(weighted, u, v, attrs)
        estimate = estimate_pm25(lat, lon, sample_list, power=idw_power)
        weights = calculate_edge_weights(attrs, float(estimate["pm2_5"]))
        attrs.update(weights)
        attrs["idw_sample_count"] = int(estimate["sample_count"])
        attrs["nearest_sample_distance_m"] = float(estimate["nearest_sample_distance_m"])
    return weighted


def compare_routes(
    graph: nx.MultiDiGraph,
    origin: Mapping[str, float],
    destination: Mapping[str, float],
    samples: Iterable[Mapping[str, Any]],
    *,
    idw_power: float = 2.0,
) -> dict[str, Any]:
    """Calculate fastest and lowest estimated exposure routes for one snapshot."""
    sample_list = list(samples)
    try:
        origin_lat, origin_lon = float(origin["lat"]), float(origin["lon"])
        destination_lat, destination_lon = float(destination["lat"]), float(destination["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RouteInputError("origin and destination must each contain numeric lat and lon.") from exc

    source = snap_to_nearest_node(graph, origin_lat, origin_lon)
    target = snap_to_nearest_node(graph, destination_lat, destination_lon)
    weighted_graph = add_environmental_edge_weights(graph, sample_list, idw_power=idw_power)

    fastest_graph = build_objective_digraph(weighted_graph, weight="travel_time_s")
    cleanest_graph = build_objective_digraph(weighted_graph, weight="exposure_cost")

    fastest_result = astar_search(
        fastest_graph,
        source,
        target,
        weight="travel_time_s",
        heuristic=fastest_heuristic(fastest_graph, target),
    )
    cleanest_result = astar_search(
        cleanest_graph,
        source,
        target,
        weight="exposure_cost",
        heuristic=cleanest_heuristic(cleanest_graph, target),
    )

    fastest = summarize_route(fastest_graph, fastest_result, weight="travel_time_s")
    cleanest = summarize_route(cleanest_graph, cleanest_result, weight="exposure_cost")

    if fastest["exposure_index_ug_min_m3"] > 0:
        reduction_pct = (
            (fastest["exposure_index_ug_min_m3"] - cleanest["exposure_index_ug_min_m3"])
            / fastest["exposure_index_ug_min_m3"]
            * 100.0
        )
    else:
        reduction_pct = None

    sample_sources = sorted({str(sample.get("source", "unspecified")) for sample in sample_list})
    valid_times = sorted({str(sample.get("valid_time")) for sample in sample_list if sample.get("valid_time")})
    model_resolutions = [sample.get("model_resolution_km") for sample in sample_list if sample.get("model_resolution_km") is not None]
    temporal_resolutions = [sample.get("temporal_resolution_hours") for sample in sample_list if sample.get("temporal_resolution_hours") is not None]

    return {
        "origin_node": str(source),
        "destination_node": str(target),
        "fastest_route": fastest,
        "cleanest_route": cleanest,
        "comparison": {
            "exposure_reduction_percent": reduction_pct,
            "extra_travel_time_s": cleanest["duration_s"] - fastest["duration_s"],
            "extra_travel_time_min": (cleanest["duration_s"] - fastest["duration_s"]) / 60.0,
        },
        "data_quality": {
            "sources": sample_sources,
            "valid_times": valid_times,
            "sample_count": len(sample_list),
            "model_resolution_km": max(model_resolutions) if model_resolutions else None,
            "temporal_resolution_hours": max(temporal_resolutions) if temporal_resolutions else None,
            "note": (
                "Coverage percent means route length with a valid model input; it does not mean "
                "roadside sensor coverage. Route-level PM2.5 values are modelled estimates. "
                "OSM road-class multipliers are project heuristics, not roadside measurements."
            ),
        },
        "assumptions": {
            "network_type": "drive",
            "idw_power": idw_power,
            "exposure_unit": "µg·min/m³",
            "speed_model": "fixed project speed by OSM road class; not live traffic",
            "departure_time_model": "one fixed environmental snapshot per route comparison",
        },
    }
