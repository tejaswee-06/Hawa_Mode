"""Route comparison engine: fastest (Red) vs lowest estimated exposure (Green).

Orchestration originally from Tejaswee's `routing/route_service.py`; rebuilt on
the unified RoadGraph / EnvironmentField so that Rahul's real graph export and
normalized snapshot feed the routing engine directly.

Search vs evaluation (masterplan 10D):
  * the Green A* minimises sum(C_e x t_e) over ONE frozen snapshot taken at the
    departure time (edge costs never change during a run);
  * both routes are then EVALUATED time-dependently: PM2.5 is looked up at each
    edge's estimated entry time. Both numbers are returned and labelled.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..config import IST_OFFSET_SECONDS
from ..exposure.environment import EdgeEnvironment
from ..exposure.exposure import evaluate_route, route_geometry
from ..geospatial.graph_loader import RoadGraph
from .astar import cleanest_route, fastest_route

IST = timezone(timedelta(seconds=IST_OFFSET_SECONDS))


def iso_pair(epoch: float) -> dict:
    dt = datetime.fromtimestamp(epoch, tz=timezone.utc)
    return {"utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"), "local": dt.astimezone(IST).isoformat(timespec="minutes")}


def route_payload(graph: RoadGraph, result, evaluation: dict, objective: str) -> dict:
    coords = route_geometry(graph, result.edge_path)
    return {
        "objective": objective,
        "node_ids": [str(graph.node_ids[n]) for n in result.node_path],
        "edge_ids": [graph.edge_id[e] for e in result.edge_path],
        "geometry": {"type": "LineString", "coordinates": coords},          # GeoJSON [lon, lat]
        "leaflet_positions": [[lat, lon] for lon, lat in coords],           # React-Leaflet [lat, lon]
        **evaluation,
        "search": result.stats(graph),
    }


def compare_routes(graph: RoadGraph, edge_env: EdgeEnvironment | None, source: int, target: int,
                   departure_epoch: float, *, tolerance: float, include_segments: bool = False) -> dict:
    warnings: list[str] = []
    fast = fastest_route(graph, source, target)
    frozen = edge_env.scenario_concentration(departure_epoch) if edge_env is not None else None

    fast_eval = evaluate_route(graph, fast.edge_path, departure_epoch, edge_env,
                               frozen_concentration=frozen, include_segments=include_segments)
    fastest = route_payload(graph, fast, fast_eval, "minimum estimated travel time")

    cleanest = None
    c_min = None
    if frozen is None:
        reason = ("no environmental snapshot is loaded" if edge_env is None else
                  "no valid PM2.5 forecast covers the departure time")
        warnings.append(f"Lowest-exposure route unavailable: {reason}. Run ingestion (POST /ingest/run) or pick a "
                        "departure time inside the forecast horizon (GET /forecast/status).")
    else:
        clean, c_min = cleanest_route(graph, source, target, frozen)
        clean_eval = evaluate_route(graph, clean.edge_path, departure_epoch, edge_env,
                                    frozen_concentration=frozen, include_segments=include_segments)
        cleanest = route_payload(graph, clean, clean_eval, "minimum estimated concentration-time exposure")
        cleanest["search"]["c_min_ug_m3"] = c_min

    comparison = build_comparison(fastest, cleanest, tolerance)
    for r in (fastest, cleanest):
        if r and r.get("exposure_status") == "partial":
            warnings.append(f"{r['objective']}: {r['fallback_edges']} edge(s) used the conservative fallback "
                            "concentration (no valid forecast at their entry time); coverage reduced.")
        if r and r.get("road_class_fallback_edges"):
            warnings.append(f"{r['objective']}: {r['road_class_fallback_edges']} edge(s) have an unmapped OSM road "
                            "class and use the conservative fallback multiplier/speed.")
    return {"fastest_route": fastest, "cleanest_route": cleanest, "comparison": comparison, "warnings": warnings}


def build_comparison(fastest: dict, cleanest: dict | None, tolerance: float) -> dict:
    if cleanest is None:
        return {"verdict": "cleanest_unavailable", "same_route": None, "meaningful_difference": False,
                "recommended_route": "fastest",
                "message": "Only the fastest route could be computed: environmental data is unavailable for this departure time.",
                "tolerance_relative": tolerance}
    same = fastest["edge_ids"] == cleanest["edge_ids"]
    ef = fastest.get("exposure_index_ug_h_m3")
    ec = cleanest.get("exposure_index_ug_h_m3")
    basis = "time_dependent"
    if ef is None or ec is None:
        ef, ec = fastest.get("exposure_frozen_snapshot_ug_h_m3"), cleanest.get("exposure_frozen_snapshot_ug_h_m3")
        basis = "frozen_snapshot"
    diff = (ef - ec) if (ef is not None and ec is not None) else None
    pct = (diff / ef * 100.0) if (diff is not None and ef and ef > 0) else None
    extra_t = cleanest["duration_s"] - fastest["duration_s"]
    detour = cleanest["distance_m"] - fastest["distance_m"]
    out = {
        "exposure_basis": basis,
        "exposure_unit": "µg·h/m³",
        "fastest_exposure_ug_h_m3": ef,
        "cleanest_exposure_ug_h_m3": ec,
        "exposure_difference_ug_h_m3": diff,
        "exposure_reduction_percent": pct,
        "extra_travel_time_s": extra_t,
        "extra_travel_time_min": extra_t / 60.0,
        "extra_travel_time_percent": (extra_t / fastest["duration_s"] * 100.0) if fastest["duration_s"] > 0 else None,
        "detour_m": detour,
        "detour_percent": (detour / fastest["distance_m"] * 100.0) if fastest["distance_m"] > 0 else None,
        "same_route": same,
        "tolerance_relative": tolerance,
        "recommended_route": "fastest",
    }
    if same:
        out.update(verdict="same_route", meaningful_difference=False,
                   message="The fastest route is also the lowest estimated-exposure route for this departure.")
    elif pct is None:
        out.update(verdict="no_meaningful_difference", meaningful_difference=False,
                   message="Exposure could not be compared reliably.")
    elif pct / 100.0 > tolerance:
        out.update(verdict="lower_exposure_route_found", meaningful_difference=True, recommended_route="cleanest",
                   message=(f"The Green route has an estimated {pct:.1f}% lower concentration-time exposure index and "
                            f"takes {extra_t / 60.0:+.1f} min compared with the fastest route. This is a modelled estimate, "
                            "not a measurement or health outcome."))
    elif pct / 100.0 < -tolerance:
        out.update(verdict="cleanest_not_lower_when_time_dependent", meaningful_difference=False,
                   message=("Under the time-dependent evaluation the Green route is not lower than the fastest route "
                            "(it was optimised on the departure-time snapshot). Treat the routes as equivalent."))
    else:
        out.update(verdict="no_meaningful_difference", meaningful_difference=False,
                   message=(f"The routes differ by {pct:.1f}% in estimated exposure, which is within the declared "
                            f"uncertainty band of {tolerance * 100:.0f}%. No meaningful lower-exposure winner is claimed; "
                            "the fastest route is recommended."))
    return out
