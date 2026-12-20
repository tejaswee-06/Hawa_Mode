"""Select storage implementations by configuration (HAWA_STORAGE_BACKEND=local|aws)."""
from __future__ import annotations

from ..config import Settings
from .base import ObjectStore, SnapshotStore


def make_object_store(settings: Settings) -> ObjectStore:
    if settings.storage_backend == "aws":
        import boto3
        from ..aws.s3_storage import S3Store
        return S3Store(boto3.client("s3", region_name=settings.region), settings.bucket)
    from .local_fs import LocalObjectStore
    root = settings.data_dir / ("fixture_store" if settings.data_mode == "fixture" else "")
    return LocalObjectStore(root)


def make_snapshot_store(settings: Settings) -> SnapshotStore:
    if settings.storage_backend == "aws":
        import boto3
        from ..aws.dynamodb_storage import DynamoStore
        return DynamoStore(boto3.resource("dynamodb", region_name=settings.region).Table(settings.table))
    from .sqlite_store import SQLiteSnapshotStore
    return SQLiteSnapshotStore(settings.sqlite_path)


def make_metrics(settings: Settings):
    if settings.storage_backend == "aws" and settings.metrics_enabled:
        import boto3
        from ..aws.cloudwatch_metrics import MetricsEmitter
        return MetricsEmitter(boto3.client("cloudwatch", region_name=settings.region), settings.metric_namespace, True)
    from ..aws.cloudwatch_metrics import LocalMetrics
    return LocalMetrics()
