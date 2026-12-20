"""Lambda entrypoint: S3 ObjectCreated (raw/manifests/) or direct {'manifest_key': ...} -> normalizer.
Source: Rahul's lambdas/normalizer_handler.py. Deployment POSTPONED."""
from urllib.parse import unquote_plus

import boto3

from ..cloudwatch_metrics import MetricsEmitter
from ..dynamodb_storage import DynamoStore
from ..s3_storage import S3Store
from ...config import get_settings
from ...ingestion.normalizer import process_manifest

_clients: dict = {}


def _res(kind: str, region: str):
    if kind not in _clients:
        _clients[kind] = boto3.resource(kind, region_name=region) if kind == "dynamodb" else boto3.client(kind, region_name=region)
    return _clients[kind]


def manifest_keys_from_event(event: dict) -> list[str]:
    if "manifest_key" in event:
        return [event["manifest_key"]]
    keys = []
    for rec in event.get("Records", []):
        key = unquote_plus(rec.get("s3", {}).get("object", {}).get("key", ""))
        if key.startswith("raw/manifests/") and key.endswith("manifest.json"):
            keys.append(key)
    return keys


def handler(event, context):
    s = get_settings()
    keys = manifest_keys_from_event(event or {})
    metrics = MetricsEmitter(_res("cloudwatch", s.region), s.metric_namespace, s.metrics_enabled, {"Function": "normalizer"})
    s3 = S3Store(_res("s3", s.region), s.bucket)
    dynamo = DynamoStore(_res("dynamodb", s.region).Table(s.table))
    results = []
    try:
        for k in keys:
            results.append({"manifest_key": k, **process_manifest(k, s, s3, dynamo, metrics)})
    finally:
        metrics.flush()
    return {"processed": results}
