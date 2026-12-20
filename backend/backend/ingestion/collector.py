"""Collector: Open-Meteo -> validated -> immutable raw objects (local dir or S3) + run manifest.

Source: Rahul's ingestion/collector.py; now writes through the ObjectStore interface.

Idempotent per (provider, UTC hour): a duplicate scheduler/Lambda retry finds the existing raw object and skips it.
The manifest write is what triggers the normalizer (S3 event on raw/manifests/).
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Callable, Sequence

from ..aws import cloudwatch_metrics as M
from ..storage.base import ObjectStore
from ..storage.keys import manifest_key, raw_key
from ..config import ANCHORS, CORRIDOR_ID, MODEL_DOMAIN, SCHEMA_VERSION, SOURCE_LABEL, Anchor, Settings
from ..logging_utils import get_logger, log_event
from .open_meteo_client import HttpGet, OpenMeteoError, fetch_and_validate
from .validators import MalformedResponseError, isoformat_z

log = get_logger("hawa.collector")
KINDS = ("air_quality", "weather")


class CollectionFailed(RuntimeError):
    pass


class PartialCollection(RuntimeError):
    pass


def run_collection(settings: Settings, s3: ObjectStore, metrics: M.MetricsEmitter, *, http_get: HttpGet | None = None,
                   sleep: Callable[[float], None] = time.sleep, now: datetime | None = None, force: bool = False,
                   anchors: Sequence[Anchor] = ANCHORS) -> dict:
    injected_clock = now is not None  # tests / replays pass a fixed clock; production uses the real fetch time
    now = now or datetime.now(timezone.utc)
    run_id = uuid.uuid4().hex[:12]
    metrics.add(M.COLLECTOR_INVOCATIONS)
    statuses: dict[str, str] = {}
    keys: dict[str, str] = {}
    errors: dict[str, str] = {}
    wrote_new = False

    for kind in KINDS:
        key = raw_key(kind, now)
        if not force and s3.exists(key):
            statuses[kind], keys[kind] = "skipped_duplicate", key
            metrics.add(M.DUPLICATE_SKIPPED)
            log_event(log, "duplicate_ingestion_skipped", kind=kind, key=key, run_id=run_id)
            continue
        try:
            res, params = fetch_and_validate(kind, anchors, settings, http_get=http_get, sleep=sleep)
        except (OpenMeteoError, MalformedResponseError) as exc:
            statuses[kind], errors[kind] = "failed", f"{type(exc).__name__}: {exc}"
            metrics.add(M.API_RESPONSE_FAILURES)
            log_event(log, "provider_fetch_failed", logging.ERROR, kind=kind, error=errors[kind], run_id=run_id)
            continue
        envelope = {
            "meta": {
                "schema_version": SCHEMA_VERSION, "run_id": run_id, "kind": kind, "source": SOURCE_LABEL,
                "corridor_id": CORRIDOR_ID, "provider_url": res.url, "request_params": params,
                "http_status": res.status, "attempts": res.attempts, "retrieved_at": isoformat_z(now if injected_clock else res.retrieved_at),
                "model_domain": MODEL_DOMAIN,
                "anchors": [{"anchor_id": a.anchor_id, "lat": a.lat, "lon": a.lon} for a in anchors],
            },
            "response": res.payload,  # original provider objects, untouched, one per anchor in request order
        }
        s3.put_json(key, envelope)
        statuses[kind], keys[kind] = "ok", key
        wrote_new = True
        log_event(log, "raw_object_written", kind=kind, key=key, attempts=res.attempts, run_id=run_id)

    available = {k: keys[k] for k in KINDS if k in keys}
    mkey = None
    if wrote_new:
        mkey = manifest_key(now)
        s3.put_json(mkey, {"schema_version": SCHEMA_VERSION, "run_id": run_id, "created_at": isoformat_z(now),
                           "corridor_id": CORRIDOR_ID, "raw": available, "statuses": statuses, "errors": errors})

    if all(s in ("ok", "skipped_duplicate") for s in statuses.values()):
        overall = "ok"
        metrics.add(M.INGESTION_SUCCESS)
    elif available:
        overall = "partial"
        metrics.add(M.INGESTION_FAILURE)
    else:
        overall = "failed"
        metrics.add(M.INGESTION_FAILURE)
    result = {"status": overall, "run_id": run_id, "statuses": statuses, "raw_keys": available,
              "manifest_key": mkey, "errors": errors}
    log_event(log, "collection_finished", logging.INFO if overall == "ok" else logging.WARNING, **result)
    return result
