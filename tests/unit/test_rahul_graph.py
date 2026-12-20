"""Graph tests run the REAL OSMnx pipeline offline on data/fixtures/mini_corridor.osm (no Overpass call)."""
import math
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import LineString

from backend.contracts.schemas import EDGE_FIELDS
from backend.geospatial.extract_graph import extract
from backend.geospatial.graph_export import (build_meta, enrich_graph, export_graphml, export_json, graph_version,
                                             load_graphml_typed, routing_bounds)
from backend.geospatial.graph_loader import load_graph
from backend.geospatial.graph_validation import snap_to_node, validate_graph
from backend.geospatial.road_model import classify_highway, load_road_model

XML = str(Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mini_corridor.osm")  # Rahul fixture, NOT Mumbai
ORIGIN, DEST = (19.0590, 72.8290), (19.0670, 72.8370)


@pytest.fixture(scope="module")
def G():
    g, poly, ver = extract("osm-xml", xml_path=XML)
    return g


def test_extraction_schema_and_directed(G):
    assert G.is_directed() and G.is_multigraph() and G.number_of_edges() > 0
    for *_, d in G.edges(keys=True, data=True):
        assert all(f in d for f in EDGE_FIELDS if f not in ("u", "v", "key"))
        assert d["geometry"] is not None and d["speed_kph"] > 0 and d["travel_time_s"] > 0


def test_connectivity_and_reachability(G):
    assert nx.is_strongly_connected(G)
    r = validate_graph(G, ORIGIN, DEST, max_snap_m=500)
    assert r["passed"], [c for c in r["checks"] if not c["passed"]]


def test_one_way_preserved_and_no_illegal_reverse(G):
    ow = [(u, v) for u, v, d in G.edges(data=True) if d["oneway"]]
    assert ow, "fixture contains a one-way road"
    assert any(not G.has_edge(v, u) for u, v in ow), "a one-way edge must not gain a reverse edge"


def test_missing_geometry_is_synthesized_and_flagged(G):
    flagged = [d for *_, d in G.edges(keys=True, data=True) if "geometry_synthesized" in d["data_quality_flag"]]
    assert flagged and all(isinstance(d["geometry"], LineString) for d in flagged)


def test_validation_detects_missing_geometry_and_unreachable(G):
    H = G.copy()
    u, v, k = next(iter(H.edges(keys=True)))
    H[u][v][k]["geometry"] = None
    assert not validate_graph(H, ORIGIN, DEST)["passed"]
    H2 = nx.MultiDiGraph(G)
    H2.add_node(999999, x=72.9, y=19.2)  # isolated node near nothing reachable
    rep = validate_graph(H2, ORIGIN, (19.2, 72.9), max_snap_m=500)
    names = {c["check"] for c in rep["checks"] if not c["passed"]}
    assert "origin_to_destination_reachable" in names and not rep["passed"]


def test_snap_to_nearest_node(G):
    n, dist = snap_to_node(G, 19.0590, 72.8290)
    assert dist < 500 and n in G.nodes


def test_road_multipliers_and_fallback():
    m = load_road_model()
    assert classify_highway("primary", m)[:3] == ("trunk_primary", 1.40, 30.0)
    assert classify_highway("secondary_link", m)[1] == 1.15
    assert classify_highway("tertiary", m)[1] == 0.95
    assert classify_highway("living_street", m)[1] == 0.75
    cname, mult, speed, flags = classify_highway("service", m)  # unknown => conservative, never favourable
    assert cname == "fallback" and mult == 1.40 and "road_class_fallback" in flags
    assert classify_highway(["residential", "primary"], m)[1] == 1.40  # list tags resolve conservatively
    assert "mixed_highway_tags" in classify_highway(["residential", "primary"], m)[3]


def test_edge_time_and_stable_ids(G):
    for u, v, k, d in G.edges(keys=True, data=True):
        assert d["edge_id"] == f"{u}-{v}-{k}"
        assert math.isclose(d["travel_time_s"], d["length_m"] / (d["speed_kph"] / 3.6), rel_tol=1e-9)
    g2, *_ = extract("osm-xml", xml_path=XML)
    assert graph_version(g2) == graph_version(G)  # reproducible


def test_exports_roundtrip(G, tmp_path):
    meta = build_meta(G, polygon_wkt="POLYGON EMPTY", extracted_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
                      source="osm-xml", osmnx_version="x")
    export_json(G, tmp_path / "graph.json", meta)
    export_graphml(G, tmp_path / "graph.graphml")
    RG = load_graph(tmp_path / "graph.json")          # unified loader (Tejaswee's routing consumer)
    J = RG.to_networkx()
    assert RG.n_edges == G.number_of_edges() and J.is_directed()
    X = load_graphml_typed(tmp_path / "graph.graphml")
    assert X.number_of_edges() == G.number_of_edges()
    assert all(isinstance(d["length_m"], float) and isinstance(d["geometry"], LineString) for *_, d in X.edges(keys=True, data=True))
    assert {(str(RG.node_ids[RG.edge_u[e]]), str(RG.node_ids[RG.edge_v[e]]), str(RG.edge_key[e])) for e in range(RG.n_edges)} == \
        {(str(u), str(v), str(k)) for u, v, k in G.edges(keys=True)}


def test_routing_bounds_never_unsafe(G):
    b = routing_bounds(G)  # nothing assigned yet => no positive lower bound claimed
    assert b["v_max_kph"] == 30.0 and b["safe_c_min_ug_m3"] == 0.0 and b["pm25_fully_covered"] is False


def test_json_export_handles_numpy_types(G, tmp_path):
    import json
    import numpy as np
    H = G.copy()
    u, v, k = next(iter(H.edges(keys=True)))
    H[u][v][k]["length_m"] = np.float64(12.5)
    H[u][v][k]["key_np"] = np.int64(3)
    export_json(H, tmp_path / "g.json", {"graph_version": "x"})
    assert json.loads((tmp_path / "g.json").read_text())["meta"]["graph_version"] == "x"
