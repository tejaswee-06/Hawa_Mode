"""Routing-contract CONSUMER test. This is NOT the routing engine (Tejaswee owns that). It proves that graph.json +
environment attachment contain everything an A* implementation needs, using the contract's heuristic parameters, and that
A* with those parameters matches Dijkstra on the same weights (admissibility evidence on the fixture graph only)."""
import heapq
import math
from pathlib import Path

import networkx as nx
import pytest

from backend.exposure.edge_environment import attach_environment
from backend.exposure.exposure_calculator import route_exposure
from backend.geospatial.extract_graph import extract
from backend.geospatial.graph_export import build_meta, export_json, load_graph_json, routing_bounds
from backend.geospatial.graph_validation import haversine_m, snap_to_node

XML = str(Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mini_corridor.osm")
VT = "2026-12-20T08:00:00+05:30"


def astar(G, s, t, weight, h):
    pq, best, pops = [(h(s), 0.0, s)], {s: 0.0}, 0
    prev = {}
    while pq:
        _, g, n = heapq.heappop(pq)
        pops += 1
        if n == t:
            path = [n]
            while n in prev:
                n = prev[n]
                path.append(n)
            return g, path[::-1], pops
        if g > best.get(n, math.inf):
            continue
        for _, v, k, d in G.out_edges(n, keys=True, data=True):
            ng = g + weight(d)
            if ng < best.get(v, math.inf):
                best[v], prev[v] = ng, n
                heapq.heappush(pq, (ng + h(v), ng, v))
    return math.inf, [], pops


@pytest.fixture(scope="module")
def J(tmp_path_factory):
    G, *_ = extract("osm-xml", xml_path=XML)
    recs = [{"valid_time": VT, "quality_flag": "valid", "pm2_5_ug_m3": 60.0, "latitude": 19.06, "longitude": 72.83, "anchor_id": "A01"}]
    attach_environment(G, recs, VT)
    p = tmp_path_factory.mktemp("g") / "graph.json"
    export_json(G, p, build_meta(G, polygon_wkt="x", extracted_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc), source="osm-xml", osmnx_version="x"))
    return load_graph_json(p)  # consumer path: JSON only, no osmnx


def test_consumer_has_everything_for_both_objectives(J):
    for *_, d in J.edges(keys=True, data=True):
        assert d["travel_time_s"] > 0 and d["pm25_edge_ug_m3"] > 0 and d["exposure_cost"] > 0 and d["geometry"] is not None
    assert all(isinstance(J.nodes[n]["x"], float) for n in J.nodes)


@pytest.mark.parametrize("pair", [(0, 1), (1, 0)])
def test_astar_matches_dijkstra_for_red_and_green(J, pair):
    nodes = sorted(J.nodes)
    s, t = nodes[pair[0]], nodes[-1 - pair[1]]
    b = routing_bounds(J)
    vmax = b["v_max_kph"] / 3.6
    hav = lambda n: haversine_m(J.nodes[n]["y"], J.nodes[n]["x"], J.nodes[t]["y"], J.nodes[t]["x"])  # noqa: E731
    red_h = lambda n: hav(n) / vmax  # noqa: E731
    green_h = lambda n: b["safe_c_min_ug_m3"] * (hav(n) / vmax) / 3600  # noqa: E731
    for w, h in ((lambda d: d["travel_time_s"], red_h), (lambda d: d["exposure_cost"], green_h)):
        a_cost, path, _ = astar(J, s, t, w, h)
        dj = nx.dijkstra_path_length(J, s, t, weight=lambda u, v, d: min(x for x in [w(e) for e in d.values()]))
        assert math.isclose(a_cost, dj, rel_tol=1e-9) and path


def test_heuristic_never_overestimates_on_fixture(J):
    b = routing_bounds(J)
    vmax = b["v_max_kph"] / 3.6
    nodes = sorted(J.nodes)
    t = nodes[-1]
    for n in nodes:
        true, _, _ = astar(J, n, t, lambda d: d["travel_time_s"], lambda _n: 0.0)
        h = haversine_m(J.nodes[n]["y"], J.nodes[n]["x"], J.nodes[t]["y"], J.nodes[t]["x"]) / vmax
        assert h <= true + 1e-9


def test_route_exposure_from_path_edges(J):
    nodes = sorted(J.nodes)
    _, path, _ = astar(J, nodes[0], nodes[-1], lambda d: d["exposure_cost"], lambda n: 0.0)
    edges = [min(J[a][b].values(), key=lambda d: d["exposure_cost"]) for a, b in zip(path, path[1:])]
    r = route_exposure(edges)
    assert r["coverage_by_length"] == 1.0 and math.isclose(r["exposure_index_ug_h_m3"], sum(e["exposure_cost"] for e in edges))
