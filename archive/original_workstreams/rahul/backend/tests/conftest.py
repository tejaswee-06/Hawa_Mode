import json
import os
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from backend.aws.cloudwatch_metrics import MetricsEmitter
from backend.aws.s3_storage import S3Store
from backend.config import get_settings

FIX = Path(__file__).resolve().parents[2] / "data" / "fixtures"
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
    return json.loads((FIX / "open_meteo_air_quality_SYNTHETIC.json").read_text())


@pytest.fixture
def weather_payload():
    return json.loads((FIX / "open_meteo_weather_SYNTHETIC.json").read_text())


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
