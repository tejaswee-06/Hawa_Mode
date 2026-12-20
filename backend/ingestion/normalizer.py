"""Normalizer: raw provider objects -> canonical records -> SnapshotStore (SQLite/DynamoDB) + curated JSONL.

Source: Rahul's ingestion/normalizer.py. Integration changes:
  * reads/writes through ObjectStore + SnapshotStore (works locally without AWS);
  * canonical field names `quality_flags` and `resolution` (backend/contracts/schemas.py);
  * every record carries the `low-spatial-resolution` flag for CAMS global.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..aws import cloudwatch_metrics as M
from ..config import (CORRIDOR_ID, MODEL_DOMAIN, MODEL_RESOLUTION, SCHEMA_VERSION, SOURCE_LABEL, WEATHER_VARS,
                      Settings)
from ..contracts.schemas import LOW_SPATIAL_RESOLUTION, QUALITY_STALE, QUALITY_VALID
from ..logging_utils import get_logger, log_event
from ..storage.base import ObjectStore, SnapshotStore
from ..storage.keys import CURATED_LATEST_KEY, curated_key
from .validators import (MalformedResponseError, classify_pm25, classify_weather, is_stale, isoformat_z,
                         parse_local_time, validate_hourly_payload)

log = get_logger("hawa.normalizer")
ACCEPTED_PM_UNITS = ("μg/m³", "µg/m³", "ug/m3", "ug/m³")


class NormalizationError(RuntimeError):
    pass


def _parse_iso_z(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def normalize_location(anchor: dict, air_loc: dict, weather_loc: dict | None, retrieved_at: datetime, now: datetime,
                       stale_after_hours: float, metrics: M.MetricsEmitter | None = None,
                       source: str = SOURCE_LABEL) -> list[dict]:
    validate_hourly_payload(air_loc, ("pm2_5",))
    off = air_loc["utc_offset_seconds"]
    times = air_loc["hourly"]["time"]
    pm_series = air_loc["hourly"]["pm2_5"]
    pm_unit = air_loc["hourly_units"].get("pm2_5", "")
    if pm_unit not in ACCEPTED_PM_UNITS:
        raise MalformedResponseError(f"unexpected pm2_5 unit {pm_unit!r}")

    w_by_time: dict[str, dict] = {}
    w_units: dict[str, str] = {}
    weather_ok = False
    if weather_loc is not None:
        try:
            validate_hourly_payload(weather_loc, WEATHER_VARS)
            w_units = weather_loc["hourly_units"]
            for i, t in enumerate(weather_loc["hourly"]["time"]):
                w_by_time[t] = {v: weather_loc["hourly"][v][i] for v in WEATHER_VARS}
            weather_ok = True
        except MalformedResponseError as exc:
            log_event(log, "weather_malformed_ignored", logging.WARNING, anchor=anchor["anchor_id"], error=str(exc))

    stale = is_stale(retrieved_at, now, stale_after_hours)
    out = []
    for t, raw_pm in zip(times, pm_series):
        vt = parse_local_time(t, off)
        pm, flag, reason = classify_pm25(raw_pm)
        flags = [LOW_SPATIAL_RESOLUTION]
        if reason:
            flags.append(f"pm25_{flag}:{reason}")
            if metrics:
                metrics.add(M.MISSING_ENV_FIELDS)
        if flag == QUALITY_VALID and stale:
            flag = QUALITY_STALE
            flags.append("retrieval_older_than_threshold")
            if metrics:
                metrics.add(M.STALE_DATA)
        weather = {}
        row = w_by_time.get(t) if weather_ok else None
        for v in WEATHER_VARS:
            val = classify_weather(row[v]) if row else None
            weather[v] = {"value": val, "unit": w_units.get(v)}
            if val is None:
                flags.append(f"weather_missing:{v}")
                if metrics:
                    metrics.add(M.MISSING_ENV_FIELDS)
        out.append({
            "schema_version": SCHEMA_VERSION, "corridor_id": CORRIDOR_ID, "anchor_id": anchor["anchor_id"],
            "source": source, "retrieved_at": isoformat_z(retrieved_at),
            "valid_time": vt.isoformat(), "valid_time_utc": isoformat_z(vt),
            "latitude": anchor["lat"], "longitude": anchor["lon"],
            "resolved_latitude": air_loc.get("latitude"), "resolved_longitude": air_loc.get("longitude"),
            "pm2_5_ug_m3": pm, "weather": weather, "quality_flag": flag, "quality_flags": flags,
            "model_domain": MODEL_DOMAIN, "resolution": MODEL_RESOLUTION,
        })
    return out


def process_manifest(manifest_key: str, settings: Settings, store: ObjectStore, snapshots: SnapshotStore,
                     metrics: M.MetricsEmitter, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    manifest = store.get_json(manifest_key)
    raw = manifest.get("raw", {})
    if "air_quality" not in raw:
        metrics.add(M.NORMALIZATION_FAILURES)
        raise NormalizationError(f"manifest {manifest_key} has no air_quality raw object")
    air = store.get_json(raw["air_quality"])
    weather = store.get_json(raw["weather"]) if "weather" in raw else None
    retrieved_at = _parse_iso_z(air["meta"]["retrieved_at"])
    anchors = air["meta"]["anchors"]
    source = air["meta"].get("source", SOURCE_LABEL)

    records, failures = [], 0
    for i, anchor in enumerate(anchors):
        try:
            w_loc = weather["response"][i] if weather and i < len(weather["response"]) else None
            records += normalize_location(anchor, air["response"][i], w_loc, retrieved_at, now,
                                          settings.stale_after_hours, metrics, source=source)
        except (MalformedResponseError, IndexError, KeyError, TypeError) as exc:
            failures += 1
            metrics.add(M.NORMALIZATION_FAILURES)
            log_event(log, "normalization_failed", logging.ERROR, anchor=anchor["anchor_id"], error=str(exc))

    dyn = {"written": 0, "failed": 0}
    if records:
        dyn = snapshots.put_records(records, retrieved_at, settings.hot_ttl_hours)
        if dyn["failed"]:
            metrics.add(M.DYNAMODB_FAILURES, dyn["failed"])
        metrics.add(M.RECORDS_WRITTEN, dyn["written"])
        ckey = curated_key(retrieved_at)
        store.put_jsonl(ckey, records)
        store.put_json(CURATED_LATEST_KEY, {"curated_key": ckey, "retrieved_at": isoformat_z(retrieved_at),
                                            "records": len(records), "anchors": len(anchors) - failures,
                                            "manifest_key": manifest_key})
    else:
        ckey = None
    summary = {"records": len(records), "anchor_failures": failures, "snapshot_store": dyn, "curated_key": ckey,
               "weather_available": weather is not None}
    log_event(log, "normalization_finished", logging.INFO if not (failures or dyn["failed"]) else logging.ERROR, **summary)
    if failures or dyn["failed"] or not records:
        raise NormalizationError(f"normalization incomplete: {summary}")
    return summary
