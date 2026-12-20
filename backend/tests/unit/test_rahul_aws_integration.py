"""AWS integration tests against MOCKED services (moto). These do NOT prove live AWS deployment;
see test_live_aws.py for opt-in real-AWS checks."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.aws import cloudwatch_metrics as M
from backend.aws.dynamodb_storage import DynamoStore, is_expired, pk_for, record_to_item, sk_for
from backend.contracts.schemas import DYNAMO_ITEM_FIELDS, RECORD_FIELDS
from backend.ingestion.collector import run_collection
from backend.ingestion.normalizer import NormalizationError, normalize_location, process_manifest
from backend.aws.lambdas import collector_handler, normalizer_handler
from tests.conftest import make_http

NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)


def _records(aq, w, retrieved=NOW):
    from backend.config import ANCHORS
    out = []
    for i, a in enumerate(ANCHORS):
        out += normalize_location({"anchor_id": a.anchor_id, "lat": a.lat, "lon": a.lon}, aq[i], w[i], retrieved, retrieved, 3)
    return out


def test_s3_upload_and_prefix_layout(aws):
    aws["store"].put_json("raw/x/test.json", {"a": 1})
    aws["store"].put_jsonl("curated/x.jsonl", [{"a": 1}, {"b": 2}])
    assert aws["store"].get_json("raw/x/test.json") == {"a": 1} and aws["store"].get_jsonl("curated/x.jsonl") == [{"a": 1}, {"b": 2}]
    assert aws["store"].exists("raw/x/test.json") and not aws["store"].exists("raw/nope.json")
    head = aws["s3"].head_object(Bucket="hawa-test-bucket", Key="raw/x/test.json")
    assert head["ServerSideEncryption"] == "AES256"


def test_dynamodb_write_schema_and_null_pm25(aws, aq_payload, weather_payload):
    aq_payload[0]["hourly"]["pm2_5"][5] = None
    recs = _records(aq_payload, weather_payload)
    store = DynamoStore(aws["table"])
    res = store.put_records(recs, NOW, 6)
    assert res == {"written": len(recs), "failed": 0}
    raw = aws["table"].get_item(Key={"PK": "CORRIDOR#BANDRA_GOREGAON#ANCHOR#A03", "SK": "FORECAST#2026-12-20T08:00:00+05:30"})["Item"]
    assert set(DYNAMO_ITEM_FIELDS) <= set(raw)
    null_item = aws["table"].get_item(Key={"PK": pk_for("A01"), "SK": sk_for("2026-12-20T05:00:00+05:30")})["Item"]
    assert null_item["pm25"] is None and null_item["qualityFlag"] == "missing"  # NULL, never 0


def test_ttl_attribute_is_numeric_epoch_seconds(aws, aq_payload, weather_payload):
    item = record_to_item(_records(aq_payload, weather_payload)[0], NOW, 6)
    assert int(item["expiresAt"]) == int((NOW + timedelta(hours=6)).timestamp())


def test_expiry_checked_by_application_even_if_item_still_present(aws, aq_payload, weather_payload):
    recs = _records(aq_payload, weather_payload)
    store = DynamoStore(aws["table"])
    store.put_records(recs, NOW, 6)
    vt = "2026-12-20T08:00:00+05:30"
    item, status = store.get_record("A03", vt, NOW + timedelta(hours=1))
    assert status == "fresh" and item["pm2_5_ug_m3"] is not None  # canonical record returned
    item, status = store.get_record("A03", vt, NOW + timedelta(hours=7))  # physically present, logically expired
    assert item is None and status == "expired"
    assert store.get_record("A03", "2030-01-01T00:00:00+05:30", NOW)[1] == "absent"
    win = store.query_window("A03", datetime.fromisoformat("2026-12-20T08:00:00+05:30"), datetime.fromisoformat("2026-12-20T13:00:00+05:30"), NOW + timedelta(hours=1))
    assert len(win["fresh"]) == 6 and win["expired_rejected"] == 0
    win = store.query_window("A03", datetime.fromisoformat("2026-12-20T08:00:00+05:30"), datetime.fromisoformat("2026-12-20T13:00:00+05:30"), NOW + timedelta(hours=7))
    assert win["fresh"] == [] and win["expired_rejected"] == 6
    assert is_expired({}, NOW)  # missing expiresAt => untrusted


def test_dynamodb_failure_counted_not_hidden(aq_payload, weather_payload):
    from botocore.exceptions import ClientError

    class Boom:
        def batch_writer(self, **k): raise ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "x"}}, "BatchWriteItem")
        def put_item(self, **k): raise ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "x"}}, "PutItem")
    recs = _records(aq_payload, weather_payload)
    res = DynamoStore(Boom()).put_records(recs, NOW, 6)
    assert res == {"written": 0, "failed": len(recs)}


def _collect(aws, settings, aq, w):
    return run_collection(settings, aws["store"], aws["metrics"], http_get=make_http(aq, w), now=NOW)


def test_normalizer_process_manifest_end_to_end(aws, aq_payload, weather_payload, settings):
    r = _collect(aws, settings, aq_payload, weather_payload)
    out = process_manifest(r["manifest_key"], settings, aws["store"], DynamoStore(aws["table"]), aws["metrics"], now=NOW)
    assert out["records"] == 5 * 48 and out["snapshot_store"]["failed"] == 0 and out["weather_available"]
    rows = aws["store"].get_jsonl(out["curated_key"])
    assert len(rows) == 240 and all(set(RECORD_FIELDS) <= set(x) for x in rows)
    assert aws["store"].get_json("curated/latest.json")["curated_key"] == out["curated_key"]
    assert aws["table"].scan(Select="COUNT")["Count"] == 240


def test_normalizer_air_quality_failure_raises(aws, aq_payload, weather_payload, settings):
    aws["store"].put_json("raw/manifests/dt=2026-12-20/hour=02/manifest.json", {"raw": {}})
    with pytest.raises(NormalizationError):
        process_manifest("raw/manifests/dt=2026-12-20/hour=02/manifest.json", settings, aws["store"], DynamoStore(aws["table"]), aws["metrics"], now=NOW)


def test_lambda_event_parsing_s3_notification():
    ev = {"Records": [{"s3": {"object": {"key": "raw/manifests/dt%3D2026-12-20/hour%3D02/manifest.json"}}},
                      {"s3": {"object": {"key": "raw/air_quality/dt=2026-12-20/hour=02/air_quality.json"}}}]}
    assert normalizer_handler.manifest_keys_from_event(ev) == ["raw/manifests/dt=2026-12-20/hour=02/manifest.json"]
    assert normalizer_handler.manifest_keys_from_event({"manifest_key": "raw/manifests/a/manifest.json"}) == ["raw/manifests/a/manifest.json"]
    assert normalizer_handler.manifest_keys_from_event({}) == []


def test_collector_and_normalizer_lambda_handlers(aws, aq_payload, weather_payload, monkeypatch):
    from backend.ingestion import collector as c
    real = c.run_collection
    monkeypatch.setattr(collector_handler, "run_collection",
                        lambda s, st, m, force=False: real(s, st, m, http_get=make_http(aq_payload, weather_payload), now=NOW, force=force))
    out = collector_handler.handler({}, None)
    assert out["status"] == "ok" and out["manifest_key"]
    # S3 -> normalizer event shaped like a real ObjectCreated notification
    ev = {"Records": [{"s3": {"bucket": {"name": "hawa-test-bucket"}, "object": {"key": out["manifest_key"]}}}]}
    res = normalizer_handler.handler(ev, None)
    assert res["processed"][0]["records"] == 240


def test_collector_handler_raises_on_total_failure(aws, monkeypatch):
    from backend.ingestion import collector as c
    from backend.ingestion.collector import CollectionFailed
    real = c.run_collection
    monkeypatch.setattr(collector_handler, "run_collection",
                        lambda s, st, m, force=False: real(s, st, m, http_get=lambda u, t: (503, {}, b""), now=NOW, sleep=lambda x: None))
    with pytest.raises(CollectionFailed):
        collector_handler.handler({}, None)


def test_cloudwatch_metrics_emitted(aws, aq_payload, weather_payload, settings):
    _collect(aws, settings, aq_payload, weather_payload)
    assert aws["metrics"].flush()
    names = {m["MetricName"] for m in aws["cw"].list_metrics(Namespace="HawaMode/Test")["Metrics"]}
    assert {M.COLLECTOR_INVOCATIONS, M.INGESTION_SUCCESS} <= names


def test_metric_failure_never_breaks_pipeline():
    class Bad:
        def put_metric_data(self, **k): raise RuntimeError("cw down")
    m = M.MetricsEmitter(Bad(), "X")
    m.add("A")
    assert m.flush() is False  # swallowed + logged


def test_collector_handler_raises_on_partial_and_retry_fetches_only_missing(aws, aq_payload, weather_payload, monkeypatch):
    """Audit finding: a partial result used to return normally => no retry. Now it raises; the retry skips the
    existing air-quality object and fetches only weather, then rewrites the manifest."""
    import json as _json
    from backend.ingestion import collector as c
    from backend.ingestion.collector import PartialCollection
    real = c.run_collection
    state = {"weather_ok": False}

    def http(url, timeout):
        if "air-quality-api" in url:
            return 200, {}, _json.dumps(aq_payload).encode()
        return (200, {}, _json.dumps(weather_payload).encode()) if state["weather_ok"] else (400, {}, b'{"error":true,"reason":"x"}')
    monkeypatch.setattr(collector_handler, "run_collection", lambda s, st, m, force=False: real(s, st, m, http_get=http, now=NOW, force=force, sleep=lambda x: None))
    with pytest.raises(PartialCollection):
        collector_handler.handler({}, None)
    state["weather_ok"] = True  # the Lambda async retry
    out = collector_handler.handler({}, None)
    assert out["statuses"] == {"air_quality": "skipped_duplicate", "weather": "ok"} and out["manifest_key"]
    assert set(aws["store"].get_json(out["manifest_key"])["raw"]) == {"air_quality", "weather"}
