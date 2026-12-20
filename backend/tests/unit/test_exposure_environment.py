"""Exposure maths (masterplan 9, 16B), IDW/time interpolation and missing/stale data policy."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from backend.exposure.environment import EnvironmentField
from backend.exposure.exposure import edge_exposure_index, evaluate_route
from backend.geospatial.graph_loader import graph_from_document
from backend.ingestion.synthetic import synthetic_records
from backend.routing.astar import cleanest_route

T0 = datetime(2026, 12, 20, 3, 0, tzinfo=timezone.utc)


def rec(anchor, lat, lon, t, pm, flag="valid", retrieved=T0):
    return {"anchor_id": anchor, "latitude": lat, "longitude": lon, "resolved_latitude": lat, "resolved_longitude": lon,
            "valid_time_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "retrieved_at": retrieved.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "pm2_5_ug_m3": pm, "quality_flag": flag, "source": "test", "model_domain": "cams_global", "resolution": {}}


def two_edge_graph():
    # edge 1: 15 km at 30 km/h = 0.5 h, multiplier 1.0 ; edge 2: 4 km at 16 km/h = 0.25 h, multiplier 2.0
    doc = {"meta": {"graph_version": "t"},
           "nodes": [{"id": "A", "lat": 19.0, "lon": 72.80}, {"id": "B", "lat": 19.0, "lon": 72.81},
                     {"id": "C", "lat": 19.0, "lon": 72.82}],
           "edges": [{"u": "A", "v": "B", "key": 0, "length_m": 15000, "speed_kph": 30, "road_multiplier": 1.0},
                     {"u": "B", "v": "C", "key": 0, "length_m": 4000, "speed_kph": 16, "road_multiplier": 2.0}]}
    return graph_from_document(doc)


def constant_env(value=50.0, hours=6):
    recs = [rec("X", 19.0, 72.81, T0 + timedelta(hours=h), value) for h in range(hours)]
    return EnvironmentField.from_records(recs, T0, stale_after_hours=6)


def test_hand_calculated_two_edge_route_units():
    g = two_edge_graph()
    edge_env = constant_env(50.0).bind(g)
    ev = evaluate_route(g, [0, 1], T0.timestamp(), edge_env, frozen_concentration=50.0 * g.road_multiplier)
    # E = 50*1.0*0.5 h + 50*2.0*0.25 h = 25 + 25 = 50 µg·h/m³
    assert ev["exposure_index_ug_h_m3"] == pytest.approx(50.0)
    assert ev["exposure_frozen_snapshot_ug_h_m3"] == pytest.approx(50.0)
    assert ev["duration_s"] == pytest.approx(0.75 * 3600)
    assert ev["mean_pm25_ug_m3"] == pytest.approx(50.0 / 0.75)
    assert ev["coverage_time_fraction"] == pytest.approx(1.0) and ev["exposure_status"] == "complete"
    assert edge_exposure_index(50.0, 1800) == pytest.approx(25.0)


def test_constant_scaling_scales_cost_but_not_selected_path(fixture_graph):
    conc = 37.0 * fixture_graph.road_multiplier
    a, _ = cleanest_route(fixture_graph, 0, fixture_graph.n_nodes - 1, conc)
    b, _ = cleanest_route(fixture_graph, 0, fixture_graph.n_nodes - 1, conc * 3.7)
    assert a.edge_path == b.edge_path and b.cost == pytest.approx(a.cost * 3.7)


def test_segment_timestamps_align_with_departure():
    g = two_edge_graph()
    ev = evaluate_route(g, [0, 1], T0.timestamp(), constant_env().bind(g), include_segments=True)
    assert ev["segments"][0]["entry_time_utc"] == "2026-12-20T03:00:00Z"
    assert ev["segments"][1]["entry_time_utc"] == "2026-12-20T03:30:00Z"     # after 0.5 h on edge 1
    assert ev["arrival_time_utc"] == "2026-12-20T03:45:00Z"


def test_time_dependent_lookup_uses_entry_time_and_linear_interpolation():
    g = two_edge_graph()
    recs = [rec("X", 19.0, 72.81, T0, 10.0), rec("X", 19.0, 72.81, T0 + timedelta(hours=1), 70.0)]
    ee = EnvironmentField.from_records(recs, T0, 6).bind(g)
    c0, f0 = ee.edge_concentration_at(0, T0.timestamp())
    c_half, _ = ee.edge_concentration_at(0, T0.timestamp() + 1800)
    c1, _ = ee.edge_concentration_at(1, T0.timestamp() + 1800)
    assert (c0, f0) == (pytest.approx(10.0), "valid")
    assert c_half == pytest.approx(40.0)          # halfway between 10 and 70
    assert c1 == pytest.approx(80.0)              # multiplier 2.0


def test_missing_values_are_never_zero_and_fall_back_conservatively():
    g = two_edge_graph()
    recs = [rec("X", 19.0, 72.81, T0, 30.0), rec("X", 19.0, 72.81, T0 + timedelta(hours=1), 60.0)]
    ee = EnvironmentField.from_records(recs, T0, 6).bind(g)
    # beyond horizon -> fallback = max valid base (60) x multiplier, flagged
    c, flag = ee.edge_concentration_at(1, T0.timestamp() + 5 * 3600)
    assert flag == "fallback" and c == pytest.approx(120.0) and c > 0
    ev = evaluate_route(g, [0, 1], T0.timestamp() + 3000, ee)
    assert ev["exposure_status"] == "partial" and ev["fallback_edges"] >= 1 and ev["coverage_time_fraction"] < 1
    # no data at all -> exposure unavailable, never zero
    empty = EnvironmentField.from_records([rec("X", 19.0, 72.81, T0, None, "missing")], T0, 6)
    assert not empty.has_data
    ev2 = evaluate_route(g, [0, 1], T0.timestamp(), None)
    assert ev2["exposure_index_ug_h_m3"] is None and ev2["exposure_status"] == "unavailable"


def test_gap_longer_than_three_hours_is_not_interpolated():
    g = two_edge_graph()
    recs = [rec("X", 19.0, 72.81, T0, 30.0), rec("X", 19.0, 72.81, T0 + timedelta(hours=5), 60.0)]
    ee = EnvironmentField.from_records(recs, T0, 6).bind(g)
    assert ee.base_at(T0.timestamp() + 2 * 3600) is None
    assert ee.edge_concentration_at(0, T0.timestamp() + 2 * 3600)[1] == "fallback"


def test_stale_missing_invalid_records_excluded_at_read_time():
    recs = [rec("X", 19.0, 72.81, T0, 30.0, retrieved=T0 - timedelta(hours=10)),
            rec("X", 19.0, 72.81, T0 + timedelta(hours=1), None, "missing"),
            rec("X", 19.0, 72.81, T0 + timedelta(hours=2), None, "invalid"),
            rec("X", 19.0, 72.81, T0 + timedelta(hours=3), 40.0)]
    env = EnvironmentField.from_records(recs, T0, stale_after_hours=6)
    assert env.counts == {"records": 4, "valid_used": 1, "missing": 1, "invalid": 1, "stale_excluded": 1, "other": 0}


def test_idw_exact_match_and_weighting():
    # Ported from Tejaswee's test_idw: co-located anchor wins; otherwise nearer anchor weighs more.
    doc = {"meta": {}, "nodes": [{"id": 1, "lat": 19.0, "lon": 72.80}, {"id": 2, "lat": 19.0, "lon": 72.82}],
           "edges": [{"u": 1, "v": 2, "key": 0, "length_m": 2200, "speed_kph": 30, "road_multiplier": 1.0,
                      "geometry": [[72.80, 19.0], [72.82, 19.0]]}]}
    g = graph_from_document(doc)
    mid = (float(g.mid_lat[0]), float(g.mid_lon[0]))
    exact = EnvironmentField.from_records([rec("M", *mid, T0, 10.0), rec("F", 19.0, 72.90, T0, 500.0)], T0, 6).bind(g)
    assert exact.base_at(T0.timestamp())[0] == pytest.approx(10.0)
    near_far = EnvironmentField.from_records([rec("N", 19.0, 72.812, T0, 20.0), rec("F", 19.0, 72.86, T0, 100.0)], T0, 6).bind(g)
    v = near_far.base_at(T0.timestamp())[0]
    assert 20.0 < v < 60.0


def test_synthetic_fixture_records_are_labelled():
    recs = synthetic_records(T0, hours_back=1, hours_forward=2)
    assert all(r["source"] == "SYNTHETIC-FIXTURE" and "synthetic-fixture" in r["quality_flags"] for r in recs)
    env = EnvironmentField.from_records(recs, T0, 6)
    assert env.is_synthetic and env.metadata()["is_synthetic"]
