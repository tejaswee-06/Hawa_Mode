import json
from datetime import datetime, timezone

import pytest

from backend.config import ANCHORS
from backend.ingestion.collector import run_collection
from backend.ingestion.open_meteo_client import (OpenMeteoHTTPError, OpenMeteoTimeout, fetch_and_validate, fetch_json)
from backend.ingestion.validators import MalformedResponseError
from backend.tests.conftest import make_http

NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)


def test_open_meteo_success(aq_payload, weather_payload, settings):
    calls = []
    res, params = fetch_and_validate("air_quality", ANCHORS, settings, http_get=make_http(aq_payload, weather_payload, calls))
    assert len(res.payload) == len(ANCHORS) and params["timezone"] == "Asia/Kolkata" and params["hourly"] == "pm2_5"
    assert "domains=cams_global" in calls[0] and "latitude=" in calls[0]


def test_timeout_retries_then_raises():
    n = {"c": 0}
    sleeps = []

    def http(url, timeout):
        n["c"] += 1
        raise OpenMeteoTimeout("boom")
    with pytest.raises(OpenMeteoTimeout):
        fetch_json("https://x", http_get=http, max_retries=2, sleep=sleeps.append, jitter=lambda: 0)
    assert n["c"] == 3 and sleeps == [1.0, 2.0]  # bounded exponential backoff


def test_rate_limit_honours_retry_after_then_succeeds():
    seq = [(429, {"Retry-After": "4"}, b"slow down"), (200, {}, b'{"ok": 1}')]
    sleeps = []
    res = fetch_json("https://x", http_get=lambda u, t: seq.pop(0), sleep=sleeps.append, jitter=lambda: 0)
    assert res.attempts == 2 and sleeps == [4.0]


def test_retry_after_is_capped():
    seq = [(429, {"Retry-After": "999"}, b""), (200, {}, b"{}")]
    sleeps = []
    fetch_json("https://x", http_get=lambda u, t: seq.pop(0), sleep=sleeps.append, max_delay=10, jitter=lambda: 0)
    assert sleeps == [10]


def test_4xx_not_retried():
    n = {"c": 0}

    def http(u, t):
        n["c"] += 1
        return 400, {}, b'{"error":true,"reason":"bad"}'
    with pytest.raises(OpenMeteoHTTPError):
        fetch_json("https://x", http_get=http, sleep=lambda s: None)
    assert n["c"] == 1


def test_non_json_is_malformed():
    with pytest.raises(MalformedResponseError):
        fetch_json("https://x", http_get=lambda u, t: (200, {}, b"<html>"), sleep=lambda s: None)


def test_wrong_timezone_offset_rejected(aq_payload, weather_payload, settings):
    aq_payload[0]["utc_offset_seconds"] = 0
    with pytest.raises(MalformedResponseError, match="timezone"):
        fetch_and_validate("air_quality", ANCHORS, settings, http_get=make_http(aq_payload, weather_payload))


def test_location_count_mismatch_rejected(aq_payload, weather_payload, settings):
    with pytest.raises(MalformedResponseError):
        fetch_and_validate("air_quality", ANCHORS, settings, http_get=make_http(aq_payload[:2], weather_payload))


def test_collection_writes_raw_and_manifest_then_is_idempotent(aws, aq_payload, weather_payload, settings):
    http = make_http(aq_payload, weather_payload)
    r1 = run_collection(settings, aws["store"], aws["metrics"], http_get=http, now=NOW)
    assert r1["status"] == "ok" and set(r1["raw_keys"]) == {"air_quality", "weather"}
    keys = {o["Key"] for o in aws["s3"].list_objects_v2(Bucket="hawa-test-bucket")["Contents"]}
    assert "raw/air_quality/dt=2026-12-20/hour=02/air_quality.json" in keys and r1["manifest_key"] in keys
    env = aws["store"].get_json(r1["raw_keys"]["air_quality"])
    assert env["meta"]["retrieved_at"].endswith("Z") and env["response"] == aq_payload  # original preserved
    r2 = run_collection(settings, aws["store"], aws["metrics"], http_get=http, now=NOW)
    assert r2["statuses"] == {"air_quality": "skipped_duplicate", "weather": "skipped_duplicate"} and r2["manifest_key"] is None


def test_partial_failure_is_reported(aws, aq_payload, weather_payload, settings):
    def http(url, timeout):
        if "air-quality-api" not in url:
            return 400, {}, b'{"error":true,"reason":"nope"}'
        return 200, {}, json.dumps(aq_payload).encode()
    r = run_collection(settings, aws["store"], aws["metrics"], http_get=http, now=NOW, sleep=lambda s: None)
    assert r["status"] == "partial" and r["statuses"]["weather"] == "failed" and "weather" in r["errors"]
    assert r["manifest_key"]  # air quality alone still flows to the normalizer


def test_total_failure(aws, settings):
    r = run_collection(settings, aws["store"], aws["metrics"], http_get=lambda u, t: (400, {}, b"{}"), now=NOW, sleep=lambda s: None)
    assert r["status"] == "failed" and r["manifest_key"] is None
