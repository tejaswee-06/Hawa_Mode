"""Lambda entrypoint: EventBridge Scheduler -> collector. Source: Rahul's lambdas/collector_handler.py. Deployment POSTPONED."""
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
    if result["status"] == "failed":
        raise CollectionFailed(f"all providers failed: {result['errors']}")
    if result["status"] == "partial":
        # Raise so Lambda's async retry runs again; the already-written raw object is skipped (idempotent)
        # and only the failed provider is re-fetched. Also surfaces in the Lambda Errors alarm.
        raise PartialCollection(f"partial ingestion: {result['errors']}")
    return result
