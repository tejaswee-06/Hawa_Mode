"""Unified graph loader: Rahul's export format (authoritative) + Tejaswee's schema-v1 (compatibility)."""
import json

import numpy as np
import pytest

from backend.geospatial.graph_loader import GraphFormatError, SnapError, graph_from_document, load_graph
from tests.conftest import DIAMOND_GRAPH, FIXTURE_GRAPH, RAHUL_MINI_GRAPH


def test_loads_rahul_export_format_fixture_graph(fixture_graph):
    meta = json.loads((FIXTURE_GRAPH.parent / "graph_meta.json").read_text(encoding="utf-8"))
    assert fixture_graph.n_nodes == meta["n_nodes"] and fixture_graph.n_edges == meta["n_edges"]
    assert fixture_graph.meta["is_fixture"] is True and fixture_graph.meta["loader_format"] == "rahul-export"
    assert fixture_graph.oneway.sum() > 0                                  # one-way restrictions kept
    pairs = list(zip(fixture_graph.edge_u.tolist(), fixture_graph.edge_v.tolist()))
    assert len(pairs) > len(set(pairs))                                    # parallel edges kept
    assert any(";" in h for h in fixture_graph.highway)                    # list-valued OSM highway
    assert all(len(g) >= 2 for g in fixture_graph.geometry)
    assert np.allclose(fixture_graph.travel_time_s, fixture_graph.length_m / (fixture_graph.speed_kph / 3.6))


def test_one_way_edges_have_no_reverse_unless_two_way(fixture_graph):
    g = fixture_graph
    pairs = set(zip(g.edge_u.tolist(), g.edge_v.tolist()))
    for e in np.where(g.oneway)[0]:
        assert (int(g.edge_v[e]), int(g.edge_u[e])) not in pairs   # no illegal reverse edge
    assert int(g.oneway.sum()) == 58


def test_loads_tejaswee_schema_v1_and_derives_costs():
    g = load_graph(DIAMOND_GRAPH)
    assert g.n_nodes == 4 and g.n_edges == 4 and g.meta["loader_format"] == "tejaswee-v1"
    i = g.highway.index("primary")
    assert g.speed_kph[i] == 30 and g.road_multiplier[i] == 1.40
    assert g.travel_time_s[i] == pytest.approx(1060 / (30 / 3.6))


def test_loads_rahul_mini_fixture():
    g = load_graph(RAHUL_MINI_GRAPH)
    assert g.n_edges > 0 and g.v_max_mps == pytest.approx(30 / 3.6)


@pytest.mark.parametrize("doc,msg", [
    ({"edges": []}, "nodes"),
    ({"meta": {}, "nodes": [{"id": 1, "lat": 99, "lon": 72}], "edges": []}, "WGS84"),
    ({"meta": {}, "nodes": [{"id": 1, "lat": 19, "lon": 72}], "edges": [{"u": 1, "v": 2, "length_m": 5}]}, "not present"),
    ({"meta": {}, "nodes": [{"id": 1, "lat": 19, "lon": 72}, {"id": 2, "lat": 19.1, "lon": 72}],
      "edges": [{"u": 1, "v": 2, "length_m": -5}]}, "positive"),
    ({"nodes": [], "edges": [], "schema_version": 7}, "Unsupported"),
])
def test_rejects_invalid_documents(doc, msg):
    with pytest.raises(GraphFormatError, match=msg):
        graph_from_document(doc)


def test_snap_returns_distance_and_enforces_limit(fixture_graph):
    idx, d = fixture_graph.snap(19.0596, 72.8295, 2500)
    assert 0 <= idx < fixture_graph.n_nodes and d < 2500
    with pytest.raises(SnapError, match="corridor"):
        fixture_graph.snap(18.9, 72.8, 1000)        # far south of the corridor
    with pytest.raises(SnapError):
        fixture_graph.snap(95, 72.8)


def test_heuristic_scale_is_safe(fixture_graph):
    assert 0 < fixture_graph.heuristic_scale() <= 1.0
