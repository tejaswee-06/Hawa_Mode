import math
from pathlib import Path

import pytest

from backend.exposure.edge_environment import attach_environment, edge_environment_export, idw
from backend.exposure.exposure_calculator import edge_exposure_index, route_exposure, time_dependent_route_exposure
from backend.geospatial.extract_graph import extract
from backend.geospatial.graph_export import routing_bounds

XML = str(Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mini_corridor.osm")


def test_hand_calculated_two_edge_route():
    edges = [{"edge_id": "a", "pm25_edge_ug_m3": 70.0, "travel_time_s": 360.0, "length_m": 1000},   # 70*0.1h = 7
             {"edge_id": "b", "pm25_edge_ug_m3": 30.0, "travel_time_s": 1800.0, "length_m": 3000}]  # 30*0.5h = 15
    r = route_exposure(edges)
    assert math.isclose(r["exposure_index_ug_h_m3"], 22.0) and r["coverage_by_length"] == 1.0 and not r["partial"]
    assert r["inhaled_mass_ug"] is None  # no ventilation configured => index only


def test_ventilation_linear_and_units():
    edges = [{"pm25_edge_ug_m3": 60.0, "travel_time_s": 600.0, "length_m": 1}]
    a = route_exposure(edges, 0.02)["inhaled_mass_ug"]   # 60 ug/m3 * 0.02 m3/min * 10 min = 12 ug
    b = route_exposure(edges, 0.04)["inhaled_mass_ug"]
    assert math.isclose(a, 12.0) and math.isclose(b, 2 * a)


def test_missing_concentration_not_zero_filled():
    edges = [{"edge_id": "a", "pm25_edge_ug_m3": 50.0, "travel_time_s": 3600.0, "length_m": 1000},
             {"edge_id": "b", "pm25_edge_ug_m3": None, "travel_time_s": 3600.0, "length_m": 1000},
             {"edge_id": "c", "pm25_edge_ug_m3": float("nan"), "travel_time_s": 3600.0, "length_m": 2000}]
    r = route_exposure(edges)
    assert r["partial"] and r["missing_edge_ids"] == ["b", "c"] and math.isclose(r["coverage_by_length"], 0.25)


def test_negative_inputs_rejected():
    with pytest.raises(ValueError):
        edge_exposure_index(-1, 10)


def test_time_dependent_lookup_uses_elapsed_time():
    edges = [{"pm25_edge_ug_m3": None, "travel_time_s": 3600.0, "length_m": 1}, {"pm25_edge_ug_m3": None, "travel_time_s": 3600.0, "length_m": 1}]
    r = time_dependent_route_exposure(edges, lambda e, t: 10.0 if t < 3600 else 100.0)
    assert math.isclose(r["exposure_index_ug_h_m3"], 110.0)


def test_idw_and_attach_environment():
    assert idw(19.0, 72.8, []) is None
    assert idw(19.0, 72.8, [(19.0, 72.8, 40.0, "A"), (19.1, 72.9, 80.0, "B")]) == 40.0
    G, *_ = extract("osm-xml", xml_path=XML)
    vt = "2026-12-20T08:00:00+05:30"
    recs = [{"valid_time": vt, "quality_flag": "valid", "pm2_5_ug_m3": 50.0, "latitude": 19.06, "longitude": 72.83, "anchor_id": "A01"},
            {"valid_time": vt, "quality_flag": "missing", "pm2_5_ug_m3": None, "latitude": 19.07, "longitude": 72.84, "anchor_id": "A02"},
            {"valid_time": vt, "quality_flag": "stale", "pm2_5_ug_m3": 999.0, "latitude": 19.07, "longitude": 72.84, "anchor_id": "A03"}]
    rep = attach_environment(G, recs, vt)
    assert rep["anchors_used"] == ["A01"] and rep["edges_missing"] == 0
    for *_, d in G.edges(keys=True, data=True):
        assert math.isclose(d["pm25_edge_ug_m3"], 50.0 * d["road_multiplier"])  # PM2.5_edge = base x multiplier
        assert math.isclose(d["exposure_cost"], d["pm25_edge_ug_m3"] * d["travel_time_s"] / 3600)
        assert "low_spatial_resolution" in d["data_quality_flag"] and "pm25_unassigned" not in d["data_quality_flag"]
    b = routing_bounds(G)
    assert b["pm25_fully_covered"] and b["safe_c_min_ug_m3"] == min(d["pm25_edge_ug_m3"] for *_, d in G.edges(keys=True, data=True))
    side = edge_environment_export(G, vt, "2026-12-20T02:30:00Z", "open-meteo-cams")
    assert len(side["edges"]) == G.number_of_edges()


def test_no_usable_anchor_leaves_edges_missing_never_zero():
    G, *_ = extract("osm-xml", xml_path=XML)
    rep = attach_environment(G, [], "2026-12-20T08:00:00+05:30")
    assert rep["edges_missing"] == G.number_of_edges()
    assert all(math.isnan(d["pm25_edge_ug_m3"]) and "pm25_missing" in d["data_quality_flag"] for *_, d in G.edges(keys=True, data=True))
    assert routing_bounds(G)["safe_c_min_ug_m3"] == 0.0  # zero heuristic when no safe lower bound
