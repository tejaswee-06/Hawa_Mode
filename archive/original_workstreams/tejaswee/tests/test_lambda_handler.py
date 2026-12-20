import base64
import json

import pytest

from backend.api.lambda_handler import _parse_body, lambda_handler
from backend.routing.route_service import RouteInputError


def test_parse_api_gateway_json_body():
    body = {"origin": {"lat": 19.0, "lon": 72.8}}
    parsed = _parse_body({"body": json.dumps(body)})
    assert parsed == body


def test_parse_base64_json_body():
    raw = json.dumps({"mode": "drive"}).encode()
    event = {"body": base64.b64encode(raw).decode(), "isBase64Encoded": True}
    assert _parse_body(event) == {"mode": "drive"}


def test_parse_bad_json_fails_cleanly():
    with pytest.raises(RouteInputError):
        _parse_body({"body": "{not json"})


def test_options_preflight_does_not_touch_aws():
    response = lambda_handler({"requestContext": {"http": {"method": "OPTIONS"}}}, None)
    assert response["statusCode"] == 204


def test_non_post_method_is_rejected():
    response = lambda_handler({"httpMethod": "GET"}, None)
    assert response["statusCode"] == 405
    assert json.loads(response["body"])["error"]


def test_missing_body_fields_return_400_without_aws_access():
    response = lambda_handler({"body": json.dumps({"mode": "walk"})}, None)
    assert response["statusCode"] == 400
    assert "drive" in json.loads(response["body"])["error"]


class _FakeTable:
    def __init__(self, records_by_pk):
        self.records_by_pk = records_by_pk

    def query(self, **kwargs):
        expression_values = kwargs["KeyConditionExpression"].get_expression()["values"]
        pk = expression_values[0].get_expression()["values"][1]
        return {"Items": self.records_by_pk.get(pk, [])}


class _FakeResource:
    def __init__(self, table):
        self._table = table

    def Table(self, name):
        assert name == "HawaMode-EnvironmentalSnapshots"
        return self._table


def test_latest_samples_selects_newest_common_valid_time_and_skips_expired(monkeypatch):
    import time
    import backend.api.lambda_handler as module

    now = int(time.time())
    pk1 = "CORRIDOR#BANDRA_GOREGAON#ANCHOR#A01"
    pk2 = "CORRIDOR#BANDRA_GOREGAON#ANCHOR#A02"
    records = {
        pk1: [
            {"validTime": "2026-12-20T10:00:00+05:30", "latitude": 19.0, "longitude": 72.8, "pm2_5": 30, "expiresAt": now + 3600},
            {"validTime": "2026-12-20T09:00:00+05:30", "latitude": 19.0, "longitude": 72.8, "pm2_5": 25, "expiresAt": now + 3600},
            {"validTime": "2026-12-20T11:00:00+05:30", "latitude": 19.0, "longitude": 72.8, "pm2_5": 99, "expiresAt": now - 10},
        ],
        pk2: [
            {"validTime": "2026-12-20T10:00:00+05:30", "latitude": 19.1, "longitude": 72.9, "pm2_5": 40, "expiresAt": now + 3600},
            {"validTime": "2026-12-20T09:00:00+05:30", "latitude": 19.1, "longitude": 72.9, "pm2_5": 35, "expiresAt": now + 3600},
        ],
    }
    fake_table = _FakeTable(records)
    monkeypatch.setattr(module.boto3, "resource", lambda *args, **kwargs: _FakeResource(fake_table))
    monkeypatch.setenv("ANCHOR_IDS", "A01,A02")
    monkeypatch.setenv("CORRIDOR_ID", "BANDRA_GOREGAON")
    samples = module._latest_samples("2026-12-20T10:05:00+05:30")
    assert len(samples) == 2
    assert {sample["valid_time"] for sample in samples} == {"2026-12-20T10:00:00+05:30"}
    assert all(sample["pm2_5"] != 99 for sample in samples)
