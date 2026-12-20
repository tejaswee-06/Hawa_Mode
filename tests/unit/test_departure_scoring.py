"""Six-hour departure scoring (masterplan section 11)."""
from datetime import datetime, timedelta, timezone

import pytest

from backend.departure.scoring import score_departures
from backend.exposure.environment import EnvironmentField
from backend.routing.astar import fastest_route
from tests.unit.test_exposure_environment import rec

T0 = datetime(2026, 12, 20, 3, 0, tzinfo=timezone.utc)
ANCH = [("A", 19.06, 72.83), ("B", 19.11, 72.84), ("C", 19.165, 72.845)]


def env_with(values_by_hour, hours=None, now=T0):
    recs = []
    for h, v in enumerate(values_by_hour):
        if hours is not None and h not in hours:
            continue
        for a, la, lo in ANCH:
            recs.append(rec(a, la, lo, T0 + timedelta(hours=h), v))
    return EnvironmentField.from_records(recs, now, 6)


def run(g, env, **kw):
    s, t = 0, g.n_nodes - 1
    fr = fastest_route(g, s, t)
    return score_departures(g, env.bind(g), s, t, T0.timestamp(), fr.edge_path, **kw)


def test_six_candidates_and_falling_pollution_recommends_later(fixture_graph):
    env = env_with([120, 110, 90, 70, 50, 40, 35, 35, 35, 35, 35, 35])
    out = run(fixture_graph, env)
    assert out["candidates_evaluated"] == 6 and len(out["candidates"]) == 6
    assert out["status"] == "ok" and all(c["status"] == "ok" for c in out["candidates"])
    exps = [c["cleanest_exposure_ug_h_m3"] for c in out["candidates"]]
    assert exps == sorted(exps, reverse=True)
    rec_ = out["recommendation"]
    assert rec_["best_offset_hours"] == 5 and rec_["meaningful"] and rec_["improvement_vs_now_percent"] > 10
    assert "lowest modelled exposure" in rec_["message"]


def test_flat_pollution_reports_no_meaningful_difference(fixture_graph):
    out = run(fixture_graph, env_with([50] * 12))
    assert out["recommendation"]["meaningful"] is False
    assert "No evaluated departure window" in out["recommendation"]["message"]


def test_route_beyond_forecast_horizon_is_partial(fixture_graph):
    out = run(fixture_graph, env_with([50, 50, 50, 50, 50, 50]))         # data only to T0+5h
    statuses = [c["status"] for c in out["candidates"]]
    assert statuses[0] == "ok" and statuses[-1] in ("partial", "unavailable")
    assert out["status"] == "partial"


def test_no_data_at_any_candidate_is_unavailable(fixture_graph):
    env = env_with([50] * 12, hours={11})   # only far-future data
    out = run(fixture_graph, env)
    assert out["status"] == "unavailable" and out["recommendation"] is None


def test_candidates_use_time_dependent_values_not_one_timestamp(fixture_graph):
    # pollution rises sharply after T0+20min: a frozen single-timestamp calculation would ignore it.
    env = env_with([20, 200, 200, 200, 200, 200, 200, 200])
    out = run(fixture_graph, env, candidates=1)
    c = out["candidates"][0]
    assert c["cleanest_mean_pm25_ug_m3"] > 20 * 1.2   # entry-time lookups saw the rise
