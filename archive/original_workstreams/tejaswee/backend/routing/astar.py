"""A* routing with admissible time and exposure lower-bound heuristics."""
from __future__ import annotations

import heapq
import itertools
import math
from typing import Callable, Hashable, Any

import networkx as nx

from backend.exposure.idw import haversine_m

Node = Hashable


class RoutingError(ValueError):
    """Raised when an objective graph cannot be searched safely."""


def build_objective_digraph(
    graph: nx.MultiDiGraph | nx.DiGraph,
    *,
    weight: str,
) -> nx.DiGraph:
    """Collapse parallel directed edges, retaining the lowest objective cost.

    The selected edge's remaining attributes (geometry, PM2.5, length, etc.)
    are carried into the DiGraph so route metrics describe the selected road.
    """
    if not graph.is_directed():
        raise RoutingError("Hawa Mode requires a directed drive graph.")
    result = nx.DiGraph()
    result.graph.update(graph.graph)
    result.add_nodes_from((node, dict(attrs)) for node, attrs in graph.nodes(data=True))

    if graph.is_multigraph():
        iterator = graph.edges(keys=True, data=True)
        for u, v, key, attrs in iterator:
            _add_if_better(result, u, v, attrs, weight, key)
    else:
        for u, v, attrs in graph.edges(data=True):
            _add_if_better(result, u, v, attrs, weight, None)

    if result.number_of_edges() == 0:
        raise RoutingError("Objective graph has no routable edges.")
    return result


def _add_if_better(
    result: nx.DiGraph,
    u: Node,
    v: Node,
    attrs: dict[str, Any],
    weight: str,
    edge_key: Any,
) -> None:
    try:
        cost = float(attrs[weight])
    except (KeyError, TypeError, ValueError) as exc:
        raise RoutingError(f"Every edge must contain numeric '{weight}'.") from exc
    if not math.isfinite(cost) or cost < 0:
        raise RoutingError(f"Edge {u}->{v} has invalid negative/non-finite '{weight}'.")
    current = result.get_edge_data(u, v)
    if current is None or cost < float(current[weight]):
        copied = dict(attrs)
        copied[weight] = cost
        copied["selected_original_edge_key"] = edge_key
        result.add_edge(u, v, **copied)


def max_speed_mps(graph: nx.DiGraph) -> float:
    speeds = [float(data.get("speed_kph", 0.0)) / 3.6 for _, _, data in graph.edges(data=True)]
    positive = [speed for speed in speeds if math.isfinite(speed) and speed > 0]
    if not positive:
        raise RoutingError("No positive speed values found in objective graph.")
    return max(positive)


def minimum_edge_concentration(graph: nx.DiGraph) -> float:
    concentrations = [float(data["pm25_edge"]) for _, _, data in graph.edges(data=True)]
    if not concentrations or any((not math.isfinite(c) or c < 0) for c in concentrations):
        raise RoutingError("All edges must have finite, non-negative pm25_edge values.")
    return min(concentrations)


def fastest_heuristic(graph: nx.DiGraph, goal: Node) -> Callable[[Node], float]:
    """Admissible lower bound in seconds: great-circle distance / max speed."""
    if goal not in graph:
        raise RoutingError(f"Goal node {goal!r} is not in graph.")
    vmax = max_speed_mps(graph)
    goal_lat = float(graph.nodes[goal]["y"])
    goal_lon = float(graph.nodes[goal]["x"])

    def heuristic(node: Node) -> float:
        node_lat = float(graph.nodes[node]["y"])
        node_lon = float(graph.nodes[node]["x"])
        return haversine_m(node_lat, node_lon, goal_lat, goal_lon) / vmax

    return heuristic


def cleanest_heuristic(graph: nx.DiGraph, goal: Node) -> Callable[[Node], float]:
    """Admissible lower bound in µg·min/m³ using C_min and max graph speed."""
    if goal not in graph:
        raise RoutingError(f"Goal node {goal!r} is not in graph.")
    c_min = minimum_edge_concentration(graph)
    vmax = max_speed_mps(graph)
    goal_lat = float(graph.nodes[goal]["y"])
    goal_lon = float(graph.nodes[goal]["x"])

    def heuristic(node: Node) -> float:
        distance_m = haversine_m(
            float(graph.nodes[node]["y"]),
            float(graph.nodes[node]["x"]),
            goal_lat,
            goal_lon,
        )
        # Exposure edge cost uses concentration × minutes.
        return c_min * (distance_m / vmax) / 60.0

    return heuristic


def astar_search(
    graph: nx.DiGraph,
    source: Node,
    target: Node,
    *,
    weight: str,
    heuristic: Callable[[Node], float],
) -> dict[str, Any]:
    """Run A* and return nodes, objective cost and count of expanded nodes.

    Uses lazy duplicate heap entries and stale-entry checks. This implementation
    permits reopening a node if a better g-score is found, although the supplied
    heuristics are consistent for a well-formed OSMnx graph and fixed costs.
    """
    if source not in graph or target not in graph:
        raise RoutingError("Source and target must both exist in the graph.")
    if source == target:
        return {"nodes": [source], "cost": 0.0, "nodes_expanded": 1}

    counter = itertools.count()
    g_score: dict[Node, float] = {source: 0.0}
    came_from: dict[Node, Node] = {}
    heap: list[tuple[float, int, Node, float]] = []

    h0 = float(heuristic(source))
    if not math.isfinite(h0) or h0 < 0:
        raise RoutingError("Heuristic must return finite, non-negative values.")
    heapq.heappush(heap, (h0, next(counter), source, 0.0))
    nodes_expanded = 0

    while heap:
        _, _, current, queued_g = heapq.heappop(heap)
        best_g = g_score.get(current, math.inf)
        if queued_g > best_g + 1e-10:
            continue

        nodes_expanded += 1
        if current == target:
            path = [target]
            cursor = target
            while cursor in came_from:
                cursor = came_from[cursor]
                path.append(cursor)
            path.reverse()
            return {
                "nodes": path,
                "cost": best_g,
                "nodes_expanded": nodes_expanded,
            }

        for neighbor, edge_data in graph[current].items():
            try:
                edge_cost = float(edge_data[weight])
            except (KeyError, TypeError, ValueError) as exc:
                raise RoutingError(f"Edge {current}->{neighbor} lacks '{weight}'.") from exc
            if not math.isfinite(edge_cost) or edge_cost < 0:
                raise RoutingError(f"Edge {current}->{neighbor} has invalid '{weight}'.")

            tentative_g = best_g + edge_cost
            if tentative_g + 1e-10 < g_score.get(neighbor, math.inf):
                h_value = float(heuristic(neighbor))
                if not math.isfinite(h_value) or h_value < 0:
                    raise RoutingError("Heuristic must return finite, non-negative values.")
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                heapq.heappush(
                    heap,
                    (tentative_g + h_value, next(counter), neighbor, tentative_g),
                )

    raise nx.NetworkXNoPath(f"No directed path exists from {source!r} to {target!r}.")
