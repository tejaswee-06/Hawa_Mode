"""A* correctness: admissibility, optimality vs Dijkstra, directed/one-way, parallel edges, errors.
Intent ported from Tejaswee's tests/test_astar.py; extended per masterplan section 16A."""
import math
import random

import networkx as nx
import numpy as np
import pytest

from backend.geospatial.graph_loader import graph_from_document, load_graph
from backend.routing.astar import (NoRouteError, RoutingError, cleanest_heuristic, cleanest_route, dijkstra,
                                   fastest_heuristic, fastest_route, search)
from tests.conftest import DIAMOND_GRAPH


def _doc(nodes, edges):
    return {"meta": {"graph_version": "test"}, "nodes": [{"id": n, "lat": la, "lon": lo} for n, la, lo in nodes],
            "edges": [{"u": u, "v": v, "key": k, "length_m": L, "speed_kph": s, "road_multiplier": 1.0}
                      for u, v, k, L, s in edges]}


def test_diamond_fastest_and_cleanest_choose_different_paths():
    g = load_graph(DIAMOND_GRAPH)
    s, t = g.node_index["A"], g.node_index["D"]
    fr = fastest_route(g, s, t)
    assert [g.node_ids[n] for n in fr.node_path] == ["A", "B", "D"]
    conc = np.where(np.array(g.highway) == "primary", 98.0, 15.0)   # dirty primary, clean residential
    cr, c_min = cleanest_route(g, s, t, conc)
    assert [g.node_ids[n] for n in cr.node_path] == ["A", "C", "D"] and c_min == 15.0
    assert cr.cost == pytest.approx(dijkstra(g, s, t, conc * g.travel_time_s / 3600).cost)


def test_astar_equals_dijkstra_on_fixture_graph_both_objectives(fixture_graph):
    g = fixture_graph
    rng = random.Random(7)
    conc = np.array([rng.uniform(20, 120) for _ in range(g.n_edges)]) * g.road_multiplier
    cost_c = conc * g.travel_time_s / 3600
    G_t, G_c = g.to_networkx(g.travel_time_s), g.to_networkx(cost_c)
    for _ in range(60):
        s, t = rng.randrange(g.n_nodes), rng.randrange(g.n_nodes)
        fr = fastest_route(g, s, t)
        cr, _ = cleanest_route(g, s, t, conc)
        assert fr.cost == pytest.approx(nx.dijkstra_path_length(G_t, s, t, weight="cost"), rel=1e-9, abs=1e-9)
        assert cr.cost == pytest.approx(nx.dijkstra_path_length(G_c, s, t, weight="cost"), rel=1e-9, abs=1e-12)
        assert fr.explored_nodes <= dijkstra(g, s, t, g.travel_time_s).explored_nodes


def test_heuristics_never_overestimate_true_cost_to_go(fixture_graph):
    g = fixture_graph
    conc = 40.0 * g.road_multiplier
    cost_c = conc * g.travel_time_s / 3600
    for target in (0, g.n_nodes // 2, g.n_nodes - 1):
        h_f = fastest_heuristic(g, target)
        h_c, _ = cleanest_heuristic(g, target, conc)
        rev_t = g.to_networkx(g.travel_time_s).reverse()
        rev_c = g.to_networkx(cost_c).reverse()
        d_t = nx.single_source_dijkstra_path_length(rev_t, target, weight="cost")
        d_c = nx.single_source_dijkstra_path_length(rev_c, target, weight="cost")
        assert all(h_f[n] <= d_t[n] + 1e-6 for n in d_t)
        assert all(h_c[n] <= d_c[n] + 1e-9 for n in d_c)


def test_random_graphs_astar_matches_dijkstra():
    rng = random.Random(3)
    for trial in range(15):
        n = 40
        nodes = [(i, 19.0 + rng.random() * 0.05, 72.8 + rng.random() * 0.05) for i in range(n)]
        edges = []
        for k in range(160):
            u, v = rng.randrange(n), rng.randrange(n)
            if u == v:
                continue
            la1, lo1, la2, lo2 = nodes[u][1], nodes[u][2], nodes[v][1], nodes[v][2]
            straight = 6371008.8 * 2 * math.asin(math.sqrt(math.sin(math.radians(la2 - la1) / 2) ** 2 + math.cos(
                math.radians(la1)) * math.cos(math.radians(la2)) * math.sin(math.radians(lo2 - lo1) / 2) ** 2))
            edges.append((u, v, k, straight * rng.uniform(1.0, 1.6) + 1, rng.choice([16, 20, 24, 30])))
        g = graph_from_document(_doc(nodes, edges))
        conc = np.array([rng.uniform(5, 200) for _ in range(g.n_edges)])
        for _ in range(10):
            s, t = rng.randrange(n), rng.randrange(n)
            try:
                d = dijkstra(g, s, t, g.travel_time_s)
            except NoRouteError:
                with pytest.raises(NoRouteError):
                    fastest_route(g, s, t)
                continue
            assert fastest_route(g, s, t).cost == pytest.approx(d.cost, rel=1e-9)
            assert cleanest_route(g, s, t, conc)[0].cost == pytest.approx(
                dijkstra(g, s, t, conc * g.travel_time_s / 3600).cost, rel=1e-9)


def test_one_way_is_never_traversed_in_reverse():
    # A->B is one-way; B->A must go round via C.
    nodes = [("A", 19.0, 72.80), ("B", 19.0, 72.81), ("C", 19.01, 72.805)]
    doc = _doc(nodes, [("A", "B", 0, 1100, 30), ("B", "C", 0, 1300, 16), ("C", "A", 0, 1300, 16)])
    g = graph_from_document(doc)
    r = fastest_route(g, g.node_index["B"], g.node_index["A"])
    assert [g.node_ids[n] for n in r.node_path] == ["B", "C", "A"]


def test_unreachable_raises():
    g = graph_from_document(_doc([("A", 19.0, 72.80), ("B", 19.0, 72.81)], [("A", "B", 0, 1100, 30)]))
    with pytest.raises(NoRouteError):
        fastest_route(g, g.node_index["B"], g.node_index["A"])


def test_parallel_edges_cheapest_for_each_objective():
    nodes = [("A", 19.0, 72.80), ("B", 19.0, 72.81)]
    g = graph_from_document(_doc(nodes, [("A", "B", 0, 1100, 30), ("A", "B", 1, 1100, 16)]))
    fr = fastest_route(g, 0, 1)
    assert g.edge_key[fr.edge_path[0]] == 0
    conc = np.array([100.0, 10.0])
    cr, _ = cleanest_route(g, 0, 1, conc)
    assert g.edge_key[cr.edge_path[0]] == 1


@pytest.mark.parametrize("bad", [-1.0, float("nan"), float("inf")])
def test_invalid_costs_rejected(bad):
    g = load_graph(DIAMOND_GRAPH)
    cost = g.travel_time_s.copy()
    cost[0] = bad
    with pytest.raises(RoutingError):
        search(g, 0, 3, cost, None)


def test_zero_cmin_falls_back_to_zero_heuristic():
    g = load_graph(DIAMOND_GRAPH)
    h, c_min = cleanest_heuristic(g, 3, np.array([0.0, 5.0, 5.0, 5.0]))
    assert h is None and c_min == 0.0
    r, _ = cleanest_route(g, 0, 3, np.array([0.0, 5.0, 5.0, 5.0]))
    assert r.heuristic.startswith("zero")


def test_instrumentation_fields(fixture_graph):
    r = fastest_route(fixture_graph, 0, fixture_graph.n_nodes - 1)
    st = r.stats(fixture_graph)
    for k in ("explored_nodes", "queue_pops", "queue_pushes", "runtime_ms", "path_cost", "path_distance_m",
              "path_travel_time_s"):
        assert k in st
    assert st["queue_pops"] >= st["explored_nodes"] > 0 and st["path_travel_time_s"] == pytest.approx(r.cost)
