"""100-OD-pair simulation benchmark (masterplan section 16C).

Reproducible: random seed, OD node ids/coordinates, graph version, snapshot
timestamp and configuration are stored with the results. Both algorithms use the
same graph, speeds, environmental snapshot and OD pairs. Every pair is also
solved with Dijkstra for BOTH objectives to verify A* optimality, and the
explored-node counts of A* vs Dijkstra are reported.

Nothing here tunes road multipliers on the OD set.
"""
from __future__ import annotations

import math
import random
import statistics
import time
from datetime import datetime, timezone

import numpy as np

from ..exposure.environment import EdgeEnvironment
from ..exposure.exposure import evaluate_route
from ..geospatial.geo import haversine_m
from ..geospatial.graph_loader import RoadGraph
from ..routing.astar import NoRouteError, cleanest_route, dijkstra, fastest_route


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.array(values, dtype=float), q))


def _stats(values: list[float]) -> dict:
    vals = [v for v in values if v is not None and math.isfinite(v)]
    if not vals:
        return {"n": 0, "mean": None, "median": None, "p95": None, "min": None, "max": None}
    return {"n": len(vals), "mean": statistics.fmean(vals), "median": statistics.median(vals), "p95": _pct(vals, 95),
            "min": min(vals), "max": max(vals)}


def sample_od_pairs(graph: RoadGraph, n: int, seed: int, min_distance_m: float) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    pairs, attempts = [], 0
    while len(pairs) < n and attempts < n * 200:
        attempts += 1
        a, b = rng.randrange(graph.n_nodes), rng.randrange(graph.n_nodes)
        if a == b:
            continue
        d = haversine_m(float(graph.node_lat[a]), float(graph.node_lon[a]), float(graph.node_lat[b]), float(graph.node_lon[b]))
        if d >= min_distance_m:
            pairs.append((a, b))
    return pairs


def run_benchmark(graph: RoadGraph, edge_env: EdgeEnvironment, departure_epoch: float, *, n_pairs: int = 100,
                  seed: int = 42, min_distance_m: float = 1000.0, tolerance: float = 0.10,
                  verify_dijkstra: bool = True, data_mode: str = "live") -> dict:
    started = datetime.now(timezone.utc)
    frozen = edge_env.scenario_concentration(departure_epoch)
    if frozen is None:
        raise RuntimeError("No valid PM2.5 snapshot covers the benchmark departure time; run ingestion first.")
    pairs = sample_od_pairs(graph, n_pairs, seed, min_distance_m)
    clean_cost = frozen * graph.travel_time_s / 3600.0
    rows, failures = [], []
    for i, (s, t) in enumerate(pairs):
        t0 = time.perf_counter()
        try:
            fr = fastest_route(graph, s, t)
            cr, c_min = cleanest_route(graph, s, t, frozen)
            fe = evaluate_route(graph, fr.edge_path, departure_epoch, edge_env, frozen_concentration=frozen)
            ce = evaluate_route(graph, cr.edge_path, departure_epoch, edge_env, frozen_concentration=frozen)
        except NoRouteError as exc:
            failures.append({"pair": i, "reason": "unreachable", "detail": str(exc)})
            continue
        latency_ms = (time.perf_counter() - t0) * 1000.0
        row = {
            "pair": i,
            "origin_node": str(graph.node_ids[s]), "destination_node": str(graph.node_ids[t]),
            "origin": [float(graph.node_lat[s]), float(graph.node_lon[s])],
            "destination": [float(graph.node_lat[t]), float(graph.node_lon[t])],
            "straight_line_m": haversine_m(float(graph.node_lat[s]), float(graph.node_lon[s]),
                                           float(graph.node_lat[t]), float(graph.node_lon[t])),
            "latency_ms": latency_ms,
            "fastest": {"duration_s": fe["duration_s"], "distance_m": fe["distance_m"],
                        "exposure_frozen": fe["exposure_frozen_snapshot_ug_h_m3"],
                        "exposure_time_dependent": fe["exposure_index_ug_h_m3"],
                        "coverage_time_fraction": fe["coverage_time_fraction"],
                        "explored_nodes": fr.explored_nodes, "runtime_ms": fr.runtime_ms},
            "cleanest": {"duration_s": ce["duration_s"], "distance_m": ce["distance_m"],
                         "exposure_frozen": ce["exposure_frozen_snapshot_ug_h_m3"],
                         "exposure_time_dependent": ce["exposure_index_ug_h_m3"],
                         "coverage_time_fraction": ce["coverage_time_fraction"],
                         "explored_nodes": cr.explored_nodes, "runtime_ms": cr.runtime_ms, "c_min": c_min},
            "same_route": fr.edge_path == cr.edge_path,
        }
        if verify_dijkstra:
            df = dijkstra(graph, s, t, graph.travel_time_s)
            dc = dijkstra(graph, s, t, clean_cost)
            row["dijkstra"] = {
                "fastest_cost": df.cost, "cleanest_cost": dc.cost,
                "fastest_explored_nodes": df.explored_nodes, "cleanest_explored_nodes": dc.explored_nodes,
                "fastest_optimal": math.isclose(df.cost, fr.cost, rel_tol=1e-9, abs_tol=1e-9),
                "cleanest_optimal": math.isclose(dc.cost, cr.cost, rel_tol=1e-9, abs_tol=1e-12),
            }
        rows.append(row)

    def change(basis: str) -> dict:
        ch, lower, nomean = [], 0, 0
        for r in rows:
            ef, ec = r["fastest"][basis], r["cleanest"][basis]
            if ef is None or ec is None or ef <= 0:
                continue
            c = (ef - ec) / ef * 100.0
            ch.append(c)
            if ec < ef * (1 - 1e-9):
                lower += 1
            if abs(c) / 100.0 <= tolerance:
                nomean += 1
        n = len(ch)
        return {"exposure_change_percent": _stats(ch),
                "negative_cases": sum(1 for c in ch if c < 0),
                "lower_exposure_share": lower / n if n else None,
                "no_meaningful_difference_share": nomean / n if n else None,
                "pairs_with_exposure": n}

    pen_s = [r["cleanest"]["duration_s"] - r["fastest"]["duration_s"] for r in rows]
    pen_pct = [(r["cleanest"]["duration_s"] - r["fastest"]["duration_s"]) / r["fastest"]["duration_s"] * 100.0
               for r in rows if r["fastest"]["duration_s"] > 0]
    summary = {
        "pairs_requested": n_pairs, "pairs_sampled": len(pairs), "pairs_succeeded": len(rows),
        "failure_rate": (len(failures) / len(pairs)) if pairs else None,
        "same_route_share": (sum(r["same_route"] for r in rows) / len(rows)) if rows else None,
        "frozen_snapshot_objective": change("exposure_frozen"),
        "time_dependent_evaluation": change("exposure_time_dependent"),
        "time_penalty_min": _stats([p / 60.0 for p in pen_s]),
        "time_penalty_percent": _stats(pen_pct),
        "latency_ms": {"p50": _pct([r["latency_ms"] for r in rows], 50), "p95": _pct([r["latency_ms"] for r in rows], 95),
                       "boundary": "route engine only (fastest A* + cleanest A* + both evaluations); data already cached"},
        "astar_explored_nodes": {"fastest": _stats([r["fastest"]["explored_nodes"] for r in rows]),
                                 "cleanest": _stats([r["cleanest"]["explored_nodes"] for r in rows])},
        "coverage_time_fraction": {"fastest": _stats([r["fastest"]["coverage_time_fraction"] for r in rows]),
                                   "cleanest": _stats([r["cleanest"]["coverage_time_fraction"] for r in rows])},
    }
    if verify_dijkstra and rows:
        summary["dijkstra_verification"] = {
            "fastest_optimal_pairs": sum(r["dijkstra"]["fastest_optimal"] for r in rows),
            "cleanest_optimal_pairs": sum(r["dijkstra"]["cleanest_optimal"] for r in rows),
            "pairs_checked": len(rows),
            "dijkstra_explored_nodes": {"fastest": _stats([r["dijkstra"]["fastest_explored_nodes"] for r in rows]),
                                        "cleanest": _stats([r["dijkstra"]["cleanest_explored_nodes"] for r in rows])},
        }
    env_meta = edge_env.env.metadata()
    return {
        "benchmark_version": "1.0",
        "data_mode": data_mode,
        "is_fixture": bool(graph.meta.get("is_fixture")) or env_meta["is_synthetic"],
        "warning": (None if not (graph.meta.get("is_fixture") or env_meta["is_synthetic"]) else
                    "FIXTURE/SYNTHETIC DATA: these numbers exercise the code only. They are NOT Mumbai results."),
        "config": {"seed": seed, "n_pairs": n_pairs, "min_od_straight_line_m": min_distance_m,
                   "tolerance_relative": tolerance, "departure_utc": datetime.fromtimestamp(departure_epoch, tz=timezone.utc)
                   .strftime("%Y-%m-%dT%H:%M:%SZ"), "graph_version": graph.graph_version,
                   "graph_source": graph.meta.get("source"), "snapshot_retrieved_at": env_meta["retrieved_at_max"],
                   "snapshot_sources": env_meta["sources"], "road_multipliers": "data/config/road_model.json (unchanged)"},
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": summary,
        "failures": failures,
        "pairs": rows,
    }
