"""End-to-end ingestion run (local or AWS storage):

Open-Meteo -> Collector -> raw store -> Normalizer -> curated store + latest snapshot store.

Locally this is called by the API at startup / on a timer and by `scripts/run_ingestion.py`.
On AWS the same two steps run as separate Lambdas (EventBridge -> collector; S3 manifest -> normalizer).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from ..config import Settings
from ..logging_utils import get_logger, log_event
from ..storage.base import ObjectStore, SnapshotStore
from .collector import run_collection
from .normalizer import NormalizationError, process_manifest
from .validators import isoformat_z

log = get_logger("hawa.pipeline")
_LOCK = threading.Lock()


def run_ingestion(settings: Settings, store: ObjectStore, snapshots: SnapshotStore, metrics, *,
                  http_get=None, now: datetime | None = None, force: bool = False, sleep=None) -> dict:
    """Run one collection + normalization. Never raises for provider/network failures: returns a status."""
    now = now or datetime.now(timezone.utc)
    with _LOCK:
        kwargs = {"http_get": http_get, "now": now, "force": force}
        if sleep is not None:
            kwargs["sleep"] = sleep
        try:
            collection = run_collection(settings, store, metrics, **kwargs)
        except Exception as exc:  # noqa: BLE001 - storage problems etc. must not kill the API
            collection = {"status": "failed", "run_id": "n/a", "errors": {"collector": f"{type(exc).__name__}: {exc}"},
                          "manifest_key": None, "statuses": {}, "raw_keys": {}}
        normalization = None
        if collection.get("manifest_key"):
            try:
                normalization = process_manifest(collection["manifest_key"], settings, store, snapshots, metrics, now=now)
            except NormalizationError as exc:
                normalization = {"status": "failed", "error": str(exc)}
            except Exception as exc:  # noqa: BLE001
                normalization = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
        status = collection["status"]
        if normalization and normalization.get("status") == "failed":
            status = "failed" if status == "failed" else "partial"
        run = {
            "run_id": collection.get("run_id"), "created_at": isoformat_z(now), "status": status,
            "collection": collection, "normalization": normalization,
            "metrics": getattr(metrics, "counts", None), "object_store": store.describe(),
            "snapshot_store": snapshots.describe(),
        }
        try:
            snapshots.record_run(run)
        except Exception as exc:  # noqa: BLE001
            log_event(log, "record_run_failed", logging.WARNING, error=str(exc))
        try:
            metrics.flush()
        except Exception:  # noqa: BLE001
            pass
        log_event(log, "ingestion_finished", logging.INFO if status == "ok" else logging.WARNING,
                  status=status, run_id=run["run_id"])
        return run
