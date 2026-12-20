"""End-to-end with controlled fixtures (no internet, no AWS):

Open-Meteo (synthetic payload via injected HTTP) -> Collector -> raw store -> Normalizer -> curated store
-> SQLite snapshot -> graph loader -> exposure -> fastest A* -> cleanest A* -> unified response.
"""
import json

import pytest

from tests.conftest import NOW_FIXED, make_http

REQ = {"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"},
       "departure_time": "2026-12-20T09:00:00+05:30", "mode": "drive"}


def test_ingestion_writes_raw_curated_and_snapshot(live_service):
    data = live_service.settings.data_dir
    raws = list((data / "raw").rglob("*.json"))
    assert {p.name for p in raws} >= {"air_quality.json", "weather.json", "manifest.json"}
    curated = list((data / "curated").rglob("snapshot.jsonl"))
    assert len(curated) == 1 and len(curated[0].read_text(encoding="utf-8").splitlines()) == 5 * 48
    assert json.loads((data / "curated" / "latest.json").read_text(encoding="utf-8"))["records"] == 240
    st = live_service.forecast_status(now=NOW_FIXED)
    assert st["status"] == "ok" and st["anchor_count"] == 5 and st["valid_records_used"] == 240
    assert st["forecast_horizon"]["hours"] == 47 and "low-spatial-resolution" in st["flags"]


def test_route_compare_full_contract(live_service):
    r = live_service.compare(REQ, now=NOW_FIXED)
    assert r["status"] == "ok" and r["data_mode"] == "live"
    for key in ("fastest_route", "cleanest_route", "comparison", "departure_windows", "data_coverage",
                "source_metadata", "quality_warnings", "assumptions", "engine"):
        assert key in r
    fr, cr = r["fastest_route"], r["cleanest_route"]
    assert fr["geometry"]["type"] == "LineString" and fr["leaflet_positions"][0] == fr["geometry"]["coordinates"][0][::-1]
    assert fr["duration_s"] <= cr["duration_s"] + 1e-9                         # Red is fastest
    assert cr["exposure_frozen_snapshot_ug_h_m3"] <= fr["exposure_frozen_snapshot_ug_h_m3"] + 1e-9  # Green optimal
    assert fr["coverage_time_fraction"] == pytest.approx(1.0) and fr["exposure_status"] == "complete"
    assert r["request"]["departure"]["local"].startswith("2026-12-20T09:00")
    assert r["source_metadata"]["environment"]["sources"] == ["open-meteo-cams"]
    assert r["source_metadata"]["graph"]["is_fixture"] is True
    assert any("FIXTURE" in w for w in r["quality_warnings"])                  # fixture graph never hidden
    assert r["comparison"]["verdict"] in {"same_route", "no_meaningful_difference", "lower_exposure_route_found",
                                          "cleanest_not_lower_when_time_dependent"}
    dw = r["departure_windows"]
    assert len(dw["candidates"]) == 6 and dw["status"] == "ok"
    assert [c["offset_hours"] for c in dw["candidates"]] == list(range(6))


def test_missing_provider_values_surface_as_fallback(tmp_path, aq_payload, weather_payload):
    from backend.api.service import HawaService
    from tests.conftest import make_settings
    for loc in aq_payload:                     # null out 10:00-23:00 IST on day 1 for every anchor
        for i in range(10, 24):
            loc["hourly"]["pm2_5"][i] = None
    svc = HawaService(make_settings(tmp_path), reports_dir=tmp_path / "r")
    svc.load_graph()
    svc.ingest(http_get=make_http(aq_payload, weather_payload), now=NOW_FIXED, sleep=lambda s: None)
    r = svc.compare(dict(REQ, departure_time="2026-12-20T09:30:00+05:30"), now=NOW_FIXED)
    st = svc.forecast_status(now=NOW_FIXED)
    assert st["missing_records"] == 5 * 14
    fr = r["fastest_route"]
    assert fr["exposure_status"] == "partial" and fr["fallback_edges"] > 0 and fr["coverage_time_fraction"] < 1
    assert fr["exposure_index_ug_h_m3"] > 0                                    # fallback is conservative, not zero
    assert any("fallback" in w for w in r["quality_warnings"])
    assert any(c["status"] == "unavailable" for c in r["departure_windows"]["candidates"])


def test_departure_outside_horizon_gives_partial_response(live_service):
    r = live_service.compare(dict(REQ, departure_time="2027-01-15T09:00:00+05:30"), now=NOW_FIXED)
    assert r["status"] == "partial" and r["cleanest_route"] is None
    assert r["comparison"]["verdict"] == "cleanest_unavailable" and r["fastest_route"]["exposure_index_ug_h_m3"] is None
    assert r["departure_windows"]["status"] == "unavailable"


def test_stale_snapshot_is_not_used(live_service):
    later = NOW_FIXED.replace(hour=20)          # 17.5 h after retrieval > 6 h threshold
    r = live_service.compare(dict(REQ, departure_time="2026-12-21T09:00:00+05:30"), now=later)
    assert r["cleanest_route"] is None and any("stale" in w for w in r["quality_warnings"])
    assert live_service.forecast_status(now=later)["status"] == "stale"


def test_duplicate_ingestion_same_hour_is_idempotent(live_service, aq_payload, weather_payload):
    run = live_service.ingest(http_get=make_http(aq_payload, weather_payload), now=NOW_FIXED)
    assert run["collection"]["statuses"] == {"air_quality": "skipped_duplicate", "weather": "skipped_duplicate"}


def test_fixture_mode_never_touches_live_paths_even_with_env_overrides(monkeypatch):
    """Regression: a .env with live paths must not redirect fixture mode (found while verifying the ZIP)."""
    from backend.config import get_settings
    monkeypatch.setenv("HAWA_DATA_MODE", "fixture")
    monkeypatch.setenv("HAWA_GRAPH_PATH", "data/graph/graph.json")
    monkeypatch.setenv("HAWA_SQLITE_PATH", "data/hawa_snapshots.sqlite3")
    s = get_settings()
    assert s.graph_path.name == "graph.json" and "graph_FIXTURE" in str(s.graph_path)
    assert s.sqlite_path.name == "fixture_snapshots.sqlite3"


def test_live_mode_ignores_synthetic_records_in_store(live_service):
    from backend.ingestion.synthetic import synthetic_records
    live_service.snapshots.put_records(synthetic_records(NOW_FIXED, 2, 30), NOW_FIXED, 72)
    live_service._env_cache.clear()
    st = live_service.forecast_status(now=NOW_FIXED)
    assert st["sources"] == ["open-meteo-cams"] and "synthetic-fixture" not in st["flags"]
