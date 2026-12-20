"""Deterministic object keys shared by local and S3 object stores (source: Rahul's aws/s3_storage.py)."""
from __future__ import annotations

from datetime import datetime, timezone

PREFIXES = ("raw", "curated", "graphs", "benchmarks", "models")
CURATED_LATEST_KEY = "curated/latest.json"


def hour_partition(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return f"dt={dt:%Y-%m-%d}/hour={dt:%H}"


def raw_key(kind: str, retrieved_at: datetime) -> str:
    """One immutable object per provider per UTC hour => duplicate invocations are detected."""
    return f"raw/{kind}/{hour_partition(retrieved_at)}/{kind}.json"


def manifest_key(retrieved_at: datetime) -> str:
    return f"raw/manifests/{hour_partition(retrieved_at)}/manifest.json"


def curated_key(retrieved_at: datetime) -> str:
    return f"curated/{hour_partition(retrieved_at)}/snapshot.jsonl"


def graph_key(graph_version: str, filename: str) -> str:
    return f"graphs/{graph_version}/{filename}"
