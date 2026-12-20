"""A* and Dijkstra over the directed, multi-edge RoadGraph with fixed edge costs.

Algorithm source: Tejaswee's `routing/astar.py` (lazy duplicate heap entries,
stale-entry check, node reopening when a better g-score is found). Adapted to:
  * an edge-indexed adjacency (parallel edges relaxed individually, so the
    cheapest parallel edge for the active objective is chosen automatically),
  * a precomputed, vectorised heuristic array,
  * instrumentation required by the masterplan: explored nodes, queue pops,
    queue pushes, runtime (ms), path cost, distance and travel time.

Edge costs are a fixed NumPy vector for the whole search: they are never
mutated during a run (masterplan section 10C/10D).
"""
from __future__ import annotations

import heapq
import itertools
import math
import time
from dataclasses import dataclass

import numpy as np

from ..geospatial.graph_loader import RoadGraph


class RoutingError(ValueError):
    """Raised when a search cannot be performed safely."""


class NoRouteError(RoutingError):
    """Raised when no directed path exists between source and target."""


@dataclass
class SearchResult:
    node_path: list[int]          # node indices
    edge_path: list[int]          # edge indices
    cost: float
    explored_nodes: int           # nodes expanded (closed)
    queue_pops: int
    queue_pushes: int
    runtime_ms: float
    heuristic: str

    def stats(self, graph: RoadGraph) -> dict:
        e = np.array(self.edge_path, dtype=np.int64)
        return {
            "heuristic": self.heuristic,
            "explored_nodes": self.explored_nodes,
            "queue_pops": self.queue_pops,
            "queue_pushes": self.queue_pushes,
            "runtime_ms": round(self.runtime_ms, 3),
            "path_cost": self.cost,
            "path_edges": len(self.edge_path),
            "path_distance_m": float(graph.length_m[e].sum()) if e.size else 0.0,
            "path_travel_time_s": float(graph.travel_time_s[e].sum()) if e.size else 0.0,
        }


def validate_costs(cost: np.ndarray, graph: RoadGraph) -> None:
    if cost.shape != (graph.n_edges,):
        raise RoutingError("Cost vector must have one entry per edge.")
    if not np.all(np.isfinite(cost)) or np.any(cost < 0):
        raise RoutingError("All edge costs must be finite and non-negative (missing data must be handled before search).")


def search(graph: RoadGraph, source: int, target: int, cost: np.ndarray, heuristic: np.ndarray | None,
           heuristic_name: str = "zero") -> SearchResult:
    """Generic best-first search. heuristic=None -> Dijkstra (zero heuristic)."""
    validate_costs(cost, graph)
    if not (0 <= source < graph.n_nodes and 0 <= target < graph.n_nodes):
        raise RoutingError("Source and target must both exist in the graph.")
    if heuristic is not None:
        if heuristic.shape != (graph.n_nodes,) or not np.all(np.isfinite(heuristic)) or np.any(heuristic < 0):
            raise RoutingError("Heuristic must return finite, non-negative values for every node.")
    t0 = time.perf_counter()
    if source == target:
        return SearchResult([source], [], 0.0, 1, 1, 1, (time.perf_counter() - t0) * 1000, heuristic_name)

    h = heuristic.tolist() if heuristic is not None else None
    cost_l = cost.tolist()
    v_of = graph.edge_v.tolist()
    out = graph.out_edges
    counter = itertools.count()
    g_score: dict[int, float] = {source: 0.0}
    came_from: dict[int, int] = {}          # node -> edge index used to reach it
    heap: list[tuple[float, int, int, float]] = [((h[source] if h else 0.0), next(counter), source, 0.0)]
    pushes, pops, expanded = 1, 0, 0

    while heap:
        _, _, current, queued_g = heapq.heappop(heap)
        pops += 1
        best_g = g_score.get(current, math.inf)
        if queued_g > best_g + 1e-12:
            continue  # stale duplicate entry
        expanded += 1
        if current == target:
            edges: list[int] = []
            nodes = [target]
            cursor = target
            while cursor in came_from:
                e = came_from[cursor]
                edges.append(e)
                cursor = int(graph.edge_u[e])
                nodes.append(cursor)
            edges.reverse()
            nodes.reverse()
            return SearchResult(nodes, edges, best_g, expanded, pops, pushes,
                                (time.perf_counter() - t0) * 1000, heuristic_name)
        for e in out[current]:
            nb = v_of[e]
            tentative = best_g + cost_l[e]
            if tentative + 1e-12 < g_score.get(nb, math.inf):
                g_score[nb] = tentative
                came_from[nb] = e
                heapq.heappush(heap, (tentative + (h[nb] if h else 0.0), next(counter), nb, tentative))
                pushes += 1
    raise NoRouteError(f"No directed drive path exists from node {graph.node_ids[source]} to {graph.node_ids[target]}.")


# ------------------------------------------------------------------ heuristics
def fastest_heuristic(graph: RoadGraph, target: int) -> np.ndarray:
    """Admissible lower bound in seconds: haversine(u, goal) / v_max (masterplan 10A)."""
    return graph.distances_to(target) * graph.heuristic_scale() / graph.v_max_mps


def cleanest_heuristic(graph: RoadGraph, target: int, edge_concentration: np.ndarray) -> tuple[np.ndarray | None, float]:
    """Admissible lower bound in µg·h/m³: C_min * haversine / v_max / 3600 (masterplan 10B).

    C_min is the minimum edge concentration of the *current scenario* (after road
    multipliers and missing-data fallback). If C_min <= 0 or unavailable, returns
    (None, 0.0): zero heuristic (Dijkstra-equivalent), never an unsafe estimate.
    """
    if edge_concentration.size == 0 or not np.all(np.isfinite(edge_concentration)):
        return None, 0.0
    c_min = float(edge_concentration.min())
    if c_min <= 0:
        return None, 0.0
    return c_min * graph.distances_to(target) * graph.heuristic_scale() / graph.v_max_mps / 3600.0, c_min


def fastest_route(graph: RoadGraph, source: int, target: int) -> SearchResult:
    return search(graph, source, target, graph.travel_time_s, fastest_heuristic(graph, target), "haversine/v_max")


def cleanest_route(graph: RoadGraph, source: int, target: int, edge_concentration: np.ndarray) -> tuple[SearchResult, float]:
    """Minimise sum(C_e * t_e) with t_e in hours. Returns (result, C_min used by heuristic)."""
    cost = edge_concentration * graph.travel_time_s / 3600.0
    h, c_min = cleanest_heuristic(graph, target, edge_concentration)
    name = "C_min*haversine/v_max" if h is not None else "zero (C_min unavailable or 0)"
    return search(graph, source, target, cost, h, name), c_min


def dijkstra(graph: RoadGraph, source: int, target: int, cost: np.ndarray) -> SearchResult:
    return search(graph, source, target, cost, None, "zero (Dijkstra)")
