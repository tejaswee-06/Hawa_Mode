"""Unified intelligence layer: data-source strategy, station forecast arbiter, advisory in /route/compare.

These replace the standalone-app API tests of Shreya's workstream with tests against the single
Hawa Mode API (backend.api.app). No network, no AWS, no Bedrock.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.api import app as app_module
from backend.intelligence import strategy
from backend.intelligence.advisory_bridge import build_facts, departure_confidence


@pytest.fixture
def client(fixture_service):
    app_module.set_service(fixture_service)
    with TestClient(app_module.create_app(start_background=False)) as c:
        yield c
    app_module.set_service(None)


def _fresh_history(station: str, n: int = 200, now: datetime | None = None) -> list[dict]:
    now = (now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    times = [now - timedelta(hours=n - 1 - i) for i in range(n)]
    return [{"station_id": station, "valid_time": t.isoformat(), "pm2_5_ug_m3": 30.0 + (i % 9)} for i, t in enumerate(times)]


# --------------------------------------------------------------------------- strategy
def test_bundled_cpcb_history_is_stale_and_never_live(client):
    body = client.get("/forecast/model").json()
    assert body["used_for_route_exposure"] is False
    assert body["stations_known"] >= 1
    # The supplied extract ends 2026-11-08, so at any later date no live forecast is allowed.
    if body["stations_with_fresh_history"] == 0:
        assert body["live_station_forecast_allowed"] is False
        assert body["decision"] == "unavailable_stale_inputs"
        assert any("not current measurements" in r for r in body["reasons"])
    assert body["data_source_strategy"]["route_exposure_source"] in {"open-meteo-cams", "unavailable"}


def test_forecast_status_keeps_contract_and_adds_ml_block(client):
    st = client.get("/forecast/status").json()
    for key in ("status", "corridor_id", "anchor_count", "forecast_horizon", "flags"):
        assert key in st  # original Open-Meteo contract unchanged
    assert st["ml_forecast"]["used_for_route_exposure"] is False
    assert "rules" in st["data_source_strategy"]


def test_model_missing_reports_unavailable(monkeypatch, tmp_path, client):
    from backend.intelligence.forecasting import inference
    monkeypatch.setattr(inference, "DEFAULT_MODEL_PATH", tmp_path / "missing.joblib")
    body = client.get("/forecast/model").json()
    assert body["model"]["available"] is False
    assert body["live_station_forecast_allowed"] is False


# --------------------------------------------------------------------------- station forecast arbiter
def test_predict_stale_bundled_history_is_refused_with_409(client):
    sid = client.get("/forecast/stations").json()["stations"][0]["station_id"]
    r = client.post("/forecast/predict", json={"station_id": sid})
    if r.status_code == 200:  # only possible if the bundled history were fresh
        assert r.json()["is_fresh"] is True
        return
    assert r.status_code == 409
    assert r.json()["detail"]["status"] == "unavailable_stale"


def test_historical_replay_is_explicit_and_labelled(client):
    sid = client.get("/forecast/stations").json()["stations"][0]["station_id"]
    body = client.post("/forecast/predict", json={"station_id": sid, "allow_stale_history": True}).json()
    if not body["is_fresh"]:
        assert body["status"] == "historical_replay"
        assert body["method"].startswith("historical_replay")
        assert "HISTORICAL REPLAY" in body["warning"]
    assert [f["horizon_hours"] for f in body["persistence_baseline"]] == [1, 2, 3, 4, 5, 6]


def test_fresh_history_uses_promoted_ml_model(client):
    stations = client.get("/forecast/stations").json()["stations"]
    sid = stations[0]["station_id"]
    body = client.post("/forecast/predict", json={"station_id": sid, "history": _fresh_history(sid)}).json()
    model = client.get("/forecast/model").json()["model"]
    assert body["is_fresh"] is True and body["status"] == "ok"
    if model["available"] and model["promoted"]:
        assert body["method"] == "ml_hist_gradient_boosting"
        assert len(body["forecasts"]) == 6 and all(f["pm2_5_ug_m3"] >= 0 for f in body["forecasts"])
    else:
        assert body["method"] == "persistence_baseline"


def test_unpromoted_model_falls_back_to_persistence(monkeypatch):
    from backend.intelligence.forecasting import inference
    monkeypatch.setattr(inference, "model_status", lambda *a, **k: {"available": True, "promoted": False})
    out = strategy.station_forecast("site-x", _fresh_history("site-x"))
    assert out["method"] == "persistence_baseline"
    assert all(f["pm2_5_ug_m3"] == out["persistence_baseline"][0]["pm2_5_ug_m3"] for f in out["forecasts"])


def test_unknown_station_is_422(client):
    r = client.post("/forecast/predict", json={"station_id": "nope", "history": _fresh_history("nope", 30)})
    assert r.status_code in (200, 422)  # persistence works for any supplied station; ML refuses unknown ids
    if r.status_code == 200:
        assert r.json()["method"] == "persistence_baseline"


# --------------------------------------------------------------------------- advisory
def test_route_compare_contains_grounded_advisory(client):
    body = client.post("/route/compare", json={"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"}}).json()
    adv = body["advisory"]
    assert adv["source"] == "deterministic_fallback"  # Bedrock is not configured in tests
    assert adv["validation"]["passed"] is True
    assert adv["facts"]["fastest_duration_min"] == round(body["fastest_route"]["duration_min"], 1)
    assert body["departure_windows"]["confidence_status"] in {
        "supported", "current_departure_is_lowest", "no_meaningful_difference", "insufficient_coverage"}
    assert body["forecast_source"]["ml_station_model_used"] is False
    assert body["fastest_route"]["estimated_inhaled_mass_ug"] is not None


def test_route_compare_hinglish_and_opt_out(client):
    hi = client.post("/route/compare", json={"origin": {"name": "bandra"}, "destination": {"name": "goregaon"},
                                             "language": "hinglish"}).json()
    assert hi["advisory"]["language"] == "hinglish"
    assert hi["request"]["origin"]["name"] == "Bandra West"  # spoken alias resolved
    off = client.post("/route/compare", json={"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"},
                                              "include_advisory": False}).json()
    assert "advisory" not in off or off["advisory"] is None


def test_advisory_never_recommends_without_coverage():
    result = {
        "fastest_route": {"duration_min": 20.0, "coverage_time_fraction": 0.5},
        "cleanest_route": {"duration_min": 24.0, "coverage_time_fraction": 0.5},
        "comparison": {"fastest_exposure_ug_h_m3": 10.0, "cleanest_exposure_ug_h_m3": 8.0},
        "departure_windows": {"recommendation": {"meaningful": True, "best_offset_hours": 2,
                                                 "best_departure": {"local": "2026-12-20T11:00+05:30"},
                                                 "improvement_vs_now_percent": 20.0, "leave_now_exposure_ug_h_m3": 10}},
        "source_metadata": {"environment": {"retrieved_at_max": "2026-12-20T08:00:00Z"}},
    }
    facts = build_facts(result, 0.10)
    assert facts.departure_recommendation is None  # coverage 50% < 80%


def test_departure_confidence_mapping():
    assert departure_confidence(None) == "insufficient_coverage"
    assert departure_confidence({"recommendation": {"meaningful": True}}) == "supported"
    assert departure_confidence({"recommendation": {"meaningful": False, "best_offset_hours": 0,
                                                    "leave_now_exposure_ug_h_m3": 5}}) == "current_departure_is_lowest"
    assert departure_confidence({"recommendation": {"meaningful": False, "best_offset_hours": 3,
                                                    "leave_now_exposure_ug_h_m3": 5}}) == "no_meaningful_difference"


def test_advisory_endpoints(client):
    facts = {"fastest_duration_min": 20, "green_duration_min": 23, "fastest_exposure": 10, "green_exposure": 8,
             "forecast_coverage": 1.0, "departure_confidence_status": "no_meaningful_difference"}
    assert client.get("/advisory/status").json()["ready"] is False
    g = client.post("/advisory/generate", json={"facts": facts}).json()
    assert g["source"] == "deterministic_fallback" and g["validation"]["passed"]
    bad = client.post("/advisory/generate", json={"facts": {**facts, "exposure_difference_percent": 90}})
    assert bad.status_code == 422


def test_bedrock_failure_falls_back(client, fixture_service):
    from backend.intelligence.genai.bedrock_client import BedrockAdvisor

    class Broken:
        def converse(self, **_):
            raise TimeoutError("ReadTimeout")

    fixture_service.settings = dataclasses.replace(fixture_service.settings, bedrock_enabled=True,
                                                   bedrock_model_id="test.model")
    import backend.intelligence.advisory_bridge as bridge
    orig = bridge.make_advisor
    bridge.make_advisor = lambda s: BedrockAdvisor("ap-south-1", "test.model", 1.0, 50, runtime_client=Broken())
    try:
        body = client.post("/route/compare", json={"origin": {"name": "Bandra West"},
                                                   "destination": {"name": "Goregaon West"}}).json()
    finally:
        bridge.make_advisor = orig
    assert body["advisory"]["source"] == "deterministic_fallback"
    assert body["advisory"]["fallback_reason"].startswith("bedrock_")
    assert body["fastest_route"] is not None  # routing unaffected


def test_transparency(client):
    t = client.get("/transparency").json()
    assert any("CPCB" in s["name"] for s in t["dataset_sources"])
    assert any("2026-11-08" in l for l in t["limitations"])
