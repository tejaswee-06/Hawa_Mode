import copy
from datetime import datetime, timedelta, timezone

import pytest

from backend.aws import cloudwatch_metrics as M
from backend.config import ANCHORS
from backend.contracts.schemas import RECORD_FIELDS
from backend.ingestion.normalizer import normalize_location
from backend.ingestion.validators import (MalformedResponseError, classify_pm25, is_stale, parse_local_time,
                                          validate_hourly_payload)

NOW = datetime(2026, 12, 20, 3, 0, tzinfo=timezone.utc)
A = {"anchor_id": "A01", "lat": ANCHORS[0].lat, "lon": ANCHORS[0].lon}


class Spy:
    def __init__(self): self.names = []
    def add(self, name, value=1, unit="Count"): self.names.append(name)


def norm(aq, w, now=NOW, retrieved=NOW, spy=None):
    return normalize_location(A, aq, w, retrieved, now, 3, spy)


def test_schema_and_units(aq_payload, weather_payload):
    recs = norm(aq_payload[0], weather_payload[0])
    assert len(recs) == 48 and all(set(RECORD_FIELDS) <= set(r) for r in recs)
    r = recs[8]
    assert r["pm2_5_ug_m3"] is not None and r["quality_flag"] == "valid" and "low-spatial-resolution" in r["quality_flags"]
    assert r["weather"]["temperature_2m"]["unit"] == "°C" and r["model_domain"] == "cams_global"
    assert r["resolution"]["spatial_km_approx"] == 45


def test_timezone_conversion(aq_payload, weather_payload):
    r = norm(aq_payload[0], weather_payload[0])[8]  # 08:00 IST
    assert r["valid_time"] == "2026-12-20T08:00:00+05:30" and r["valid_time_utc"] == "2026-12-20T02:30:00Z"
    assert parse_local_time("2026-12-20T00:00", 19800).utcoffset() == timedelta(hours=5, minutes=30)


def test_missing_pm25_is_none_not_zero(aq_payload, weather_payload):
    aq = copy.deepcopy(aq_payload[0]); aq["hourly"]["pm2_5"][3] = None
    spy = Spy()
    r = norm(aq, weather_payload[0], spy=spy)[3]
    assert r["pm2_5_ug_m3"] is None and r["quality_flag"] == "missing" and M.MISSING_ENV_FIELDS in spy.names


@pytest.mark.parametrize("bad", [-5.0, float("nan"), float("inf"), "12", 5000.0, True])
def test_invalid_pm25_values(bad, aq_payload, weather_payload):
    aq = copy.deepcopy(aq_payload[0]); aq["hourly"]["pm2_5"][3] = bad
    r = norm(aq, weather_payload[0])[3]
    assert r["pm2_5_ug_m3"] is None and r["quality_flag"] == "invalid"


def test_zero_is_a_legitimate_measurement():
    assert classify_pm25(0) == (0.0, "valid", None)


def test_stale_forecast_flagged(aq_payload, weather_payload):
    spy = Spy()
    r = norm(aq_payload[0], weather_payload[0], now=NOW, retrieved=NOW - timedelta(hours=5), spy=spy)[8]
    assert r["quality_flag"] == "stale" and r["pm2_5_ug_m3"] is not None and M.STALE_DATA in spy.names
    assert is_stale(NOW - timedelta(hours=5), NOW, 3) and not is_stale(NOW - timedelta(hours=1), NOW, 3)


def test_weather_missing_is_flagged_not_filled(aq_payload):
    r = norm(aq_payload[0], None)[0]
    assert r["weather"]["temperature_2m"]["value"] is None and "weather_missing:temperature_2m" in r["quality_flags"]
    assert r["quality_flag"] == "valid"  # PM2.5 itself is still valid


def test_malformed_payloads(aq_payload):
    bad = copy.deepcopy(aq_payload[0]); del bad["hourly"]["pm2_5"]
    with pytest.raises(MalformedResponseError):
        validate_hourly_payload(bad, ("pm2_5",))
    bad = copy.deepcopy(aq_payload[0]); bad["hourly"]["pm2_5"] = bad["hourly"]["pm2_5"][:-1]
    with pytest.raises(MalformedResponseError, match="length"):
        validate_hourly_payload(bad, ("pm2_5",))
    bad = copy.deepcopy(aq_payload[0]); bad["hourly"]["time"][0] = "not-a-time"
    with pytest.raises(MalformedResponseError):
        validate_hourly_payload(bad, ("pm2_5",))
    with pytest.raises(MalformedResponseError, match="provider error"):
        validate_hourly_payload({"error": True, "reason": "x"}, ("pm2_5",))


def test_unexpected_pm_unit_rejected(aq_payload, weather_payload):
    aq = copy.deepcopy(aq_payload[0]); aq["hourly_units"]["pm2_5"] = "ppm"
    with pytest.raises(MalformedResponseError, match="unit"):
        norm(aq, weather_payload[0])
