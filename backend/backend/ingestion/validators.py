"""Validation helpers. Missing/invalid PM2.5 is NEVER silently replaced with zero.

Source: Rahul's ingestion/validators.py (unchanged logic).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import IST_OFFSET_SECONDS, PM25_MAX_PLAUSIBLE

IST = timezone(timedelta(seconds=IST_OFFSET_SECONDS))


class MalformedResponseError(ValueError):
    """Provider response does not have the structure we require."""


def validate_hourly_payload(payload: Any, required_vars: tuple[str, ...], *, expect_offset: int | None = IST_OFFSET_SECONDS) -> None:
    """Structural validation of ONE Open-Meteo location object."""
    if not isinstance(payload, dict):
        raise MalformedResponseError("payload is not an object")
    if payload.get("error"):
        raise MalformedResponseError(f"provider error: {payload.get('reason')}")
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise MalformedResponseError("missing 'hourly' object")
    times = hourly.get("time")
    if not isinstance(times, list) or not times:
        raise MalformedResponseError("missing or empty hourly.time")
    for var in required_vars:
        series = hourly.get(var)
        if not isinstance(series, list):
            raise MalformedResponseError(f"missing hourly.{var}")
        if len(series) != len(times):
            raise MalformedResponseError(f"hourly.{var} length {len(series)} != time length {len(times)}")
    if not isinstance(payload.get("hourly_units"), dict):
        raise MalformedResponseError("missing 'hourly_units'")
    off = payload.get("utc_offset_seconds")
    if not isinstance(off, int):
        raise MalformedResponseError("missing integer utc_offset_seconds")
    if expect_offset is not None and off != expect_offset:
        raise MalformedResponseError(f"utc_offset_seconds {off} != expected {expect_offset} (timezone mismatch)")
    for t in times:
        try:
            parse_local_time(t, off)
        except (TypeError, ValueError) as exc:
            raise MalformedResponseError(f"unparseable time {t!r}") from exc


def parse_local_time(value: str, utc_offset_seconds: int) -> datetime:
    """Open-Meteo returns naive local strings ('2026-12-20T08:00'); attach the response offset."""
    naive = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    return naive.replace(tzinfo=timezone(timedelta(seconds=utc_offset_seconds)))


def isoformat_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def classify_pm25(value: Any) -> tuple[float | None, str, str | None]:
    """Return (value_or_None, quality_flag, reason). Never returns 0 for missing data."""
    if value is None:
        return None, "missing", "null"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, "invalid", f"non-numeric {type(value).__name__}"
    v = float(value)
    if math.isnan(v) or math.isinf(v):
        return None, "invalid", "nan/inf"
    if v < 0:
        return None, "invalid", "negative"
    if v > PM25_MAX_PLAUSIBLE:
        return None, "invalid", f"> {PM25_MAX_PLAUSIBLE} ug/m3 implausible"
    return v, "valid", None


def classify_weather(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    v = float(value)
    return None if (math.isnan(v) or math.isinf(v)) else v


def is_stale(retrieved_at: datetime, now: datetime, stale_after_hours: float) -> bool:
    return (now - retrieved_at) > timedelta(hours=stale_after_hours)
