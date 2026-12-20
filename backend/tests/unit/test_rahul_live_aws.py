"""Opt-in LIVE checks against real AWS + real Open-Meteo. Skipped unless HAWA_LIVE_AWS=1 and resources are deployed.
  HAWA_LIVE_AWS=1 HAWA_BUCKET=<bucket> HAWA_TABLE=<table> AWS_PROFILE=<profile> pytest backend/tests/test_live_aws.py -v
"""
import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("HAWA_LIVE_AWS") != "1", reason="live AWS tests are opt-in (HAWA_LIVE_AWS=1)")


def test_live_open_meteo_reachable():
    from backend.config import ANCHORS, get_settings
    from backend.ingestion.open_meteo_client import fetch_and_validate
    res, _ = fetch_and_validate("air_quality", ANCHORS, get_settings())
    assert len(res.payload) == len(ANCHORS)


def test_live_collector_to_dynamodb():
    import boto3
    from backend.config import get_settings
    from backend.aws.lambdas import collector_handler, normalizer_handler
    s = get_settings()
    out = collector_handler.handler({"force": True}, None)
    assert out["status"] in ("ok", "partial") and out["manifest_key"]
    res = normalizer_handler.handler({"manifest_key": out["manifest_key"]}, None)
    assert res["processed"][0]["records"] > 0
    ttl = boto3.client("dynamodb", region_name=s.region).describe_time_to_live(TableName=s.table)["TimeToLiveDescription"]
    assert ttl["TimeToLiveStatus"] in ("ENABLED", "ENABLING") and ttl["AttributeName"] == "expiresAt"
