"""Lambda entrypoint: EventBridge Scheduler -> collector -> (async) normalizer.

Source: Rahul's lambdas/collector_handler.py. The project re-uses an EXISTING S3 bucket, whose
notification configuration this stack must not overwrite, so instead of an S3 event the collector
invokes the normalizer asynchronously with the manifest key it just wrote
(HAWA_NORMALIZER_FUNCTION; the normalizer already accepts {"manifest_key": ...}).
"""
import json
import os

import boto3

from ..cloudwatch_metrics import MetricsEmitter
from ..s3_storage import S3Store
from ...config import get_settings
from ...ingestion.collector import CollectionFailed, PartialCollection, run_collection

_clients: dict = {}


def _client(name: str, region: str):
    if name not in _clients:
        _clients[name] = boto3.client(name, region_name=region)
    return _clients[name]


def handler(event, context):
    s = get_settings()
    metrics = MetricsEmitter(_client("cloudwatch", s.region), s.metric_namespace, s.metrics_enabled, {"Function": "collector"})
    try:
        result = run_collection(s, S3Store(_client("s3", s.region), s.bucket), metrics,
                                force=bool((event or {}).get("force", False)))
    finally:
        metrics.flush()
    _chain_normalizer(result, s.region)
    if result["status"] == "failed":
        raise CollectionFailed(f"all providers failed: {result['errors']}")
    if result["status"] == "partial":
        # Raise so Lambda's async retry runs again; the already-written raw object is skipped (idempotent)
        # and only the failed provider is re-fetched. Also surfaces in the Lambda Errors alarm.
        raise PartialCollection(f"partial ingestion: {result['errors']}")
    return result


def _chain_normalizer(result: dict, region: str) -> None:
    fn = os.environ.get("HAWA_NORMALIZER_FUNCTION", "").strip()
    key = result.get("manifest_key")
    if not fn or not key or result.get("status") == "failed" or result.get("skipped"):
        return
    _client("lambda", region).invoke(FunctionName=fn, InvocationType="Event",
                                     Payload=json.dumps({"manifest_key": key}).encode())
    result["normalizer_invoked"] = fn
