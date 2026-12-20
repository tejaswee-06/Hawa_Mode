"""Normalizer: raw S3 objects -> normalized records -> DynamoDB hot cache + S3 curated JSONL."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..aws import cloudwatch_metrics as M
from ..aws.dynamodb_storage import DynamoStore
from ..aws.s3_storage import CURATED_LATEST_KEY, S3Store, curated_key
from ..config import (CORRIDOR_ID, MODEL_DOMAIN, MODEL_RESOLUTION, SCHEMA_VERSION, SOURCE_LABEL,
                      SPATIAL_LIMITATION_FLAG, WEATHER_VARS, Settings)
from ..logging_utils import get_logger, log_event
from .validators import (MalformedResponseError, classify_pm25, classify_weather, is_stale, isoformat_z,
                         parse_local_time, validate_hourly_payload)

log = get_logger("hawa.normalizer")


class NormalizationError(RuntimeError):
    pass


def _parse_iso_z(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def normalize_location(anchor: dict, air_loc: dict, weather_loc: dict | None, retrieved_at: datetime, now: datetime,
                       stale_after_hours: float, metrics: M.MetricsEmitter | None = None) -> list[dict]:
    validate_hourly_payload(air_loc, ("pm2_5",))
    off = air_loc["utc_offset_seconds"]
    times = air_loc["hourly"]["time"]
    pm_series = air_loc["hourly"]["pm2_5"]
    pm_unit = air_loc["hourly_units"].get("pm2_5", "")
    if pm_unit != "μg/m³":  # Open-Meteo reports micro sign as U+03BC; accept the common ASCII/µ variants
        if pm_unit.replace("µ", "μ") != "μg/m³" and pm_unit not in ("ug/m3", "ug/m³"):
            raise MalformedResponseError(f"unexpected pm2_5 unit {pm_unit!r}")

    w_by_time: dict[str, dict] = {}
    w_units: dict[str, str] = {}
    weather_ok = False
    if weather_loc is not None:
        try:
            validate_hourly_payload(weather_loc, WEATHER_VARS)
            w_units = weather_loc["hourly_units"]
            wt = weather_loc["hourly"]["time"]
            for i, t in enumerate(wt):
                w_by_time[t] = {v: weather_loc["hourly"][v][i] for v in WEATHER_VARS}
            weather_ok = True
        except MalformedResponseError as exc:
            log_event(log, "weather_malformed_ignored", logging.WARNING, anchor=anchor["anchor_id"], error=str(exc))

    stale = is_stale(retrieved_at, now, stale_after_hours)
    out = []
    for t, raw_pm in zip(times, pm_series):
        vt = parse_local_time(t, off)
        pm, flag, reason = classify_pm25(raw_pm)
        flags = [SPATIAL_LIMITATION_FLAG]
        if reason:
            flags.append(f"pm25_{flag}:{reason}")
            if metrics:
                metrics.add(M.MISSING_ENV_FIELDS)
        if flag == "valid" and stale:
            flag = "stale"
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
            "source": SOURCE_LABEL, "retrieved_at": isoformat_z(retrieved_at),
            "valid_time": vt.isoformat(), "valid_time_utc": isoformat_z(vt),
            "latitude": anchor["lat"], "longitude": anchor["lon"],
            "resolved_latitude": air_loc.get("latitude"), "resolved_longitude": air_loc.get("longitude"),
            "pm2_5_ug_m3": pm, "weather": weather, "quality_flag": flag, "flags": flags,
            "model_domain": MODEL_DOMAIN, "model_resolution": MODEL_RESOLUTION,
        })
    return out


def process_manifest(manifest_key: str, settings: Settings, s3: S3Store, dynamo: DynamoStore, metrics: M.MetricsEmitter,
                     now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    manifest = s3.get_json(manifest_key)
    raw = manifest.get("raw", {})
    if "air_quality" not in raw:
        metrics.add(M.NORMALIZATION_FAILURES)
        raise NormalizationError(f"manifest {manifest_key} has no air_quality raw object")
    air = s3.get_json(raw["air_quality"])
    weather = s3.get_json(raw["weather"]) if "weather" in raw else None
    retrieved_at = _parse_iso_z(air["meta"]["retrieved_at"])
    anchors = air["meta"]["anchors"]

    records, failures = [], 0
    for i, anchor in enumerate(anchors):
        try:
            w_loc = weather["response"][i] if weather and i < len(weather["response"]) else None
            records += normalize_location(anchor, air["response"][i], w_loc, retrieved_at, now,
                                          settings.stale_after_hours, metrics)
        except (MalformedResponseError, IndexError, KeyError, TypeError) as exc:
            failures += 1
            metrics.add(M.NORMALIZATION_FAILURES)
            log_event(log, "normalization_failed", logging.ERROR, anchor=anchor["anchor_id"], error=str(exc))

    dyn = {"written": 0, "failed": 0}
    if records:
        dyn = dynamo.put_records(records, retrieved_at, settings.hot_ttl_hours)
        if dyn["failed"]:
            metrics.add(M.DYNAMODB_FAILURES, dyn["failed"])
        metrics.add(M.RECORDS_WRITTEN, dyn["written"])
        ckey = curated_key(retrieved_at)
        s3.put_jsonl(ckey, records)
        s3.put_json(CURATED_LATEST_KEY, {"curated_key": ckey, "retrieved_at": isoformat_z(retrieved_at),
                                         "records": len(records), "anchors": len(anchors) - failures,
                                         "manifest_key": manifest_key})
    else:
        ckey = None
    summary = {"records": len(records), "anchor_failures": failures, "dynamodb": dyn, "curated_key": ckey,
               "weather_available": weather is not None}
    log_event(log, "normalization_finished", logging.INFO if not (failures or dyn["failed"]) else logging.ERROR, **summary)
    if failures or dyn["failed"] or not records:
        raise NormalizationError(f"normalization incomplete: {summary}")
    return summary
