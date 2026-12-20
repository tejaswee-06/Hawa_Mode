"""Route Lambda handler (invoked locally) and the AWS storage path under MOCKED AWS (moto).
These do NOT prove a live AWS deployment (postponed)."""
import json

import boto3
import pytest
from moto import mock_aws

from backend.aws.lambdas import route_api_handler as handler
from tests.conftest import NOW_FIXED, make_http, make_settings

REQ = {"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"},
       "departure_time": "2026-12-20T09:00:00+05:30"}


@pytest.fixture
def lam(fixture_service):
    handler._SERVICE = fixture_service
    yield handler
    handler._SERVICE = None


def _event(method, path, body=None):
    return {"requestContext": {"http": {"method": method}}, "rawPath": path,
            **({"body": json.dumps(body)} if body is not None else {})}


def test_lambda_routes(lam):
    assert lam.lambda_handler(_event("OPTIONS", "/route/compare"), None)["statusCode"] == 204
    r = lam.lambda_handler(_event("POST", "/route/compare", REQ), None)
    assert r["statusCode"] == 200 and json.loads(r["body"])["fastest_route"]["distance_m"] > 0
    assert lam.lambda_handler(_event("GET", "/forecast/status"), None)["statusCode"] == 200
    assert lam.lambda_handler(_event("GET", "/nope"), None)["statusCode"] == 404
    bad = {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/route/compare", "body": "{not json"}
    assert lam.lambda_handler(bad, None)["statusCode"] == 400
    assert lam.lambda_handler(_event("POST", "/route/compare", {"origin": "x"}), None)["statusCode"] == 400


def test_aws_backend_writer_and_route_reader_agree(tmp_path, aq_payload, weather_payload, monkeypatch):
    """Regression for audit 2.2: items written by the normalizer are readable by the route service."""
    from backend.api.service import HawaService
    with mock_aws():
        s3 = boto3.client("s3", region_name="ap-south-1")
        s3.create_bucket(Bucket="hawa-test-bucket", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        boto3.resource("dynamodb", region_name="ap-south-1").create_table(
            TableName="hawa-test-table",
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"}, {"AttributeName": "SK", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST")
        svc = HawaService(make_settings(tmp_path, storage_backend="aws", bucket="hawa-test-bucket",
                                        table="hawa-test-table", region="ap-south-1"))
        run = svc.ingest(http_get=make_http(aq_payload, weather_payload), now=NOW_FIXED, sleep=lambda s: None)
        assert run["status"] == "ok"
        assert any(k.startswith("curated/") for k in svc.store.list_keys("curated/"))
        r = svc.compare(REQ, now=NOW_FIXED)
        assert r["status"] == "ok" and r["source_metadata"]["environment"]["record_counts"]["valid_used"] > 0
        assert r["cleanest_route"] is not None
