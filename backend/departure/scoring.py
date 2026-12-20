"""Six-hour departure-window scoring (masterplan section 11, "Departure-window logic").

For each hourly candidate departure t_k = t_0 + k h (k = 0..N-1, N = 6 by default):
  1. freeze the departure scenario at t_k and run the lowest-exposure A*
     (edge costs fixed during the search);
  2. estimate each edge's entry time from the modelled travel times;
  3. look up PM2.5 at that entry time (interpolated between forecast hours);
  4. sum C_e x t_e (µg·h/m³) -> time-dependent route exposure;
  5. compare candidates and report coverage. The fastest path is scored the same way.

A candidate is `ok` only when its route is fully covered by valid forecast data
(coverage >= HAWA_MIN_COVERAGE and no unavailable edges); otherwise `partial` or
`unavailable`. The recommendation is "lowest modelled exposure among evaluated
windows" — never "clean air guaranteed". Differences inside the declared
tolerance band are reported as not meaningful.
"""
from __future__ import annotations

from ..exposure.environment import EdgeEnvironment
from ..exposure.exposure import evaluate_route
from ..geospatial.graph_loader import RoadGraph
from ..routing.astar import cleanest_route
from ..routing.route_service import iso_pair


def score_departures(graph: RoadGraph, edge_env: EdgeEnvironment | None, source: int, target: int,
                     departure_epoch: float, fastest_edge_path: list[int], *, candidates: int = 6,
                     tolerance: float = 0.10, min_coverage: float = 0.8) -> dict:
    if edge_env is None:
        return {"status": "unavailable", "reason": "no environmental snapshot loaded", "candidates": [],
                "recommendation": None}
    rows = []
    for k in range(candidates):
        t = departure_epoch + k * 3600.0
        row = {"offset_hours": k, "departure": iso_pair(t)}
        frozen = edge_env.scenario_concentration(t)
        if frozen is None:
            row.update(status="unavailable", reason="no valid forecast at this departure time (outside horizon or missing)")
            rows.append(row)
            continue
        clean, c_min = cleanest_route(graph, source, target, frozen)
        ce = evaluate_route(graph, clean.edge_path, t, edge_env, frozen_concentration=frozen)
        fe = evaluate_route(graph, fastest_edge_path, t, edge_env, frozen_concentration=frozen)
        coverage = min(ce["coverage_time_fraction"], fe["coverage_time_fraction"])
        status = "ok"
        if ce["exposure_status"] == "unavailable" or fe["exposure_status"] == "unavailable":
            status = "unavailable"
        elif coverage < min_coverage or ce["exposure_status"] == "partial" or fe["exposure_status"] == "partial":
            status = "partial"
        row.update(
            status=status,
            coverage_time_fraction=coverage,
            cleanest_exposure_ug_h_m3=ce["exposure_index_ug_h_m3"],
            cleanest_duration_min=ce["duration_min"],
            cleanest_distance_km=ce["distance_km"],
            cleanest_mean_pm25_ug_m3=ce["mean_pm25_ug_m3"],
            cleanest_edge_count=ce["edge_count"],
            fastest_exposure_ug_h_m3=fe["exposure_index_ug_h_m3"],
            fastest_duration_min=fe["duration_min"],
            fastest_mean_pm25_ug_m3=fe["mean_pm25_ug_m3"],
            arrival=iso_pair(t + ce["duration_s"]),
            search_explored_nodes=clean.explored_nodes,
        )
        rows.append(row)

    ok = [r for r in rows if r["status"] == "ok" and r.get("cleanest_exposure_ug_h_m3") is not None]
    out = {
        "candidates_evaluated": candidates,
        "candidates": rows,
        "method": ("Each candidate: frozen-snapshot lowest-exposure A* at the candidate departure, then PM2.5 looked up "
                   "at each edge's estimated entry time (time-dependent evaluation)."),
        "tolerance_relative": tolerance,
        "min_coverage": min_coverage,
        "caveat": ("Lowest modelled exposure among evaluated windows; not a guarantee of cleaner air. CAMS global is "
                   "~45 km and natively 3-hourly, so hour-to-hour differences are partly provider interpolation."),
    }
    if not ok:
        out.update(status="unavailable" if all(r["status"] == "unavailable" for r in rows) else "partial",
                   recommendation=None,
                   reason="No candidate departure is fully covered by valid forecast data.")
        return out
    best = min(ok, key=lambda r: r["cleanest_exposure_ug_h_m3"])
    now_row = rows[0] if rows[0] in ok else None
    out["status"] = "ok" if len(ok) == candidates else "partial"
    rec = {"best_offset_hours": best["offset_hours"], "best_departure": best["departure"],
           "best_cleanest_exposure_ug_h_m3": best["cleanest_exposure_ug_h_m3"]}
    if now_row is None:
        rec.update(leave_now_exposure_ug_h_m3=None, improvement_vs_now_percent=None, meaningful=False,
                   message="Leaving now is not fully covered by forecast data; the best covered window is shown.")
    else:
        e0 = now_row["cleanest_exposure_ug_h_m3"]
        imp = (e0 - best["cleanest_exposure_ug_h_m3"]) / e0 * 100.0 if e0 > 0 else 0.0
        meaningful = best["offset_hours"] != 0 and imp / 100.0 > tolerance
        rec.update(leave_now_exposure_ug_h_m3=e0, improvement_vs_now_percent=imp, meaningful=meaningful)
        if meaningful:
            rec["message"] = (f"Leaving at {best['departure']['local']} has the lowest modelled exposure among the "
                              f"evaluated windows ({imp:.1f}% lower than leaving now).")
        else:
            rec["message"] = ("No evaluated departure window is meaningfully lower than leaving now "
                              f"(differences within the {tolerance * 100:.0f}% uncertainty band).")
    out["recommendation"] = rec
    return out
