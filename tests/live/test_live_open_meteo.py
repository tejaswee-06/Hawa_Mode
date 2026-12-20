"""LIVE Open-Meteo tests — real HTTP calls. Skipped unless HAWA_LIVE_TESTS=1 (needs internet).
TEST_HAWA_MODE.bat offers to run these after the offline suite."""
import os
from datetime import datetime, timezone

import pytest

pytestmark = [pytest.mark.live, pytest.mark.skipif(os.environ.get("HAWA_LIVE_TESTS") != "1",
                                                   reason="live Open-Meteo tests are opt-in (HAWA_LIVE_TESTS=1)")]


def test_live_air_quality_contract():
    from backend.config import ANCHORS, get_settings
    from backend.ingestion.open_meteo_client import fetch_and_validate
    res, params = fetch_and_validate("air_quality", ANCHORS, get_settings())
    assert res.status == 200 and len(res.payload) == len(ANCHORS)
    loc = res.payload[0]
    assert loc["utc_offset_seconds"] == 19800 and loc["hourly_units"]["pm2_5"] in ("μg/m³", "µg/m³")
    assert any(v is not None for v in loc["hourly"]["pm2_5"])


def test_live_weather_contract():
    from backend.config import ANCHORS, WEATHER_VARS, get_settings
    from backend.ingestion.open_meteo_client import fetch_and_validate
    res, _ = fetch_and_validate("weather", ANCHORS, get_settings())
    assert all(v in res.payload[0]["hourly"] for v in WEATHER_VARS)


def test_live_end_to_end_ingestion_and_route(tmp_path):
    from backend.api.service import HawaService
    from tests.conftest import make_settings
    svc = HawaService(make_settings(tmp_path, past_days=0, forecast_days=1), reports_dir=tmp_path / "r")
    run = svc.ingest(force=True)
    assert run["status"] == "ok", run
    st = svc.forecast_status()
    assert st["status"] == "ok" and st["valid_records_used"] > 0 and st["sources"] == ["open-meteo-cams"]
    svc.load_graph()
    r = svc.compare({"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"}})
    assert r["cleanest_route"] is not None and r["data_coverage"]["fastest_time_fraction"] > 0
