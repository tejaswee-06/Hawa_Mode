import json
import os
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from backend.aws.cloudwatch_metrics import MetricsEmitter
from backend.aws.s3_storage import S3Store
from backend.config import get_settings

FIX = Path(__file__).resolve().parents[1] / "data" / "fixtures"
REGION = "ap-south-1"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(k, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("HAWA_REGION", REGION)
    monkeypatch.setenv("HAWA_BUCKET", "hawa-test-bucket")
    monkeypatch.setenv("HAWA_TABLE", "hawa-test-table")


@pytest.fixture
def aq_payload():
    return json.loads((FIX / "open_meteo_air_quality_SYNTHETIC.json").read_text(encoding="utf-8"))


@pytest.fixture
def weather_payload():
    return json.loads((FIX / "open_meteo_weather_SYNTHETIC.json").read_text(encoding="utf-8"))


@pytest.fixture
def settings():
    return get_settings()


def make_http(aq, weather, calls=None):
    def http_get(url, timeout):
        if calls is not None:
            calls.append(url)
        body = aq if "air-quality-api" in url else weather
        return 200, {}, json.dumps(body).encode()
    return http_get


@pytest.fixture
def aws():
    """Mocked AWS (moto). NOT a live AWS integration."""
    with mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket="hawa-test-bucket", CreateBucketConfiguration={"LocationConstraint": REGION})
        ddb = boto3.resource("dynamodb", region_name=REGION)
        table = ddb.create_table(
            TableName="hawa-test-table",
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"}, {"AttributeName": "SK", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST")
        cw = boto3.client("cloudwatch", region_name=REGION)
        yield {"s3": s3, "store": S3Store(s3, "hawa-test-bucket"), "ddb": ddb, "table": table, "cw": cw,
               "metrics": MetricsEmitter(cw, "HawaMode/Test", True)}


# ---------------------------------------------------------------------------
# Integrated-backend fixtures (added during integration)
# ---------------------------------------------------------------------------
import dataclasses  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_GRAPH = ROOT / "data" / "fixtures" / "graph_FIXTURE" / "graph.json"
DIAMOND_GRAPH = ROOT / "data" / "fixtures" / "tejaswee_diamond_graph_SYNTHETIC.json"
RAHUL_MINI_GRAPH = ROOT / "data" / "fixtures" / "graph_RAHUL_MINI_FIXTURE" / "graph.json"
NOW_FIXED = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)   # 08:00 IST


def make_settings(tmp_path, **overrides):
    """Explicit settings for tests (independent of any user .env)."""
    base = get_settings()
    values = dict(data_mode="live", storage_backend="local", data_dir=tmp_path / "data", graph_path=FIXTURE_GRAPH,
                  sqlite_path=tmp_path / "data" / "snap.sqlite3", hot_ttl_hours=72, stale_after_hours=6,
                  forecast_days=2, past_days=0, ingest_on_startup=False, ingest_interval_min=0, max_snap_m=2500,
                  idw_power=2.0, uncertainty_tolerance=0.10, departure_candidates=6, min_coverage=0.8,
                  metrics_enabled=False, cors_origins=("*",))
    values.update(overrides)
    return dataclasses.replace(base, **values)


@pytest.fixture
def fixture_graph():
    from backend.geospatial.graph_loader import load_graph
    return load_graph(FIXTURE_GRAPH)


@pytest.fixture
def live_service(tmp_path, aq_payload, weather_payload):
    """Live-mode service with LOCAL storage; Open-Meteo replaced by the synthetic payload (no internet)."""
    from backend.api.service import HawaService
    svc = HawaService(make_settings(tmp_path), reports_dir=tmp_path / "reports")
    svc.load_graph()
    run = svc.ingest(http_get=make_http(aq_payload, weather_payload), now=NOW_FIXED, sleep=lambda s: None)
    assert run["status"] == "ok", run
    return svc


@pytest.fixture
def fixture_service(tmp_path):
    from backend.api.service import HawaService
    svc = HawaService(make_settings(tmp_path, data_mode="fixture"), reports_dir=tmp_path / "reports")
    svc.load_graph()
    return svc
