"""SYNTHETIC environmental records for tests and the clearly-labelled FIXTURE demo mode.

These are NOT observations and NOT Open-Meteo data. Every record has
source = "SYNTHETIC-FIXTURE" and the quality flag "synthetic-fixture".
The values follow a simple deterministic diurnal curve with a north-south
gradient so that routing code paths (distinct fastest/cleanest routes,
departure ranking) can be exercised.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from ..config import ANCHORS, CORRIDOR_ID, IST_OFFSET_SECONDS, MODEL_DOMAIN, MODEL_RESOLUTION, SCHEMA_VERSION, WEATHER_VARS
from ..contracts.schemas import LOW_SPATIAL_RESOLUTION
from .validators import isoformat_z

SYNTHETIC_SOURCE = "SYNTHETIC-FIXTURE"
IST = timezone(timedelta(seconds=IST_OFFSET_SECONDS))


def synthetic_value(anchor_index: int, t: datetime) -> float:
    hour = t.astimezone(IST).hour + t.astimezone(IST).minute / 60
    diurnal = 55 + 25 * math.cos((hour - 8) / 24 * 2 * math.pi) + 10 * math.cos((hour - 21) / 12 * 2 * math.pi)
    gradient = 1.0 + 0.12 * (anchor_index - 2)   # A01 lower, A05 higher
    return round(max(5.0, diurnal * gradient), 2)


def synthetic_records(now: datetime, hours_back: int = 6, hours_forward: int = 48, anchors=ANCHORS,
                      missing: set[tuple[str, int]] | None = None, retrieved_at: datetime | None = None) -> list[dict]:
    """Hourly synthetic records from (now - hours_back) to (now + hours_forward), aligned to the hour."""
    retrieved_at = retrieved_at or now
    start = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours_back)
    out = []
    for ai, a in enumerate(anchors):
        for h in range(hours_back + hours_forward + 1):
            t = start + timedelta(hours=h)
            is_missing = missing is not None and (a.anchor_id, h) in missing
            pm = None if is_missing else synthetic_value(ai, t)
            out.append({
                "schema_version": SCHEMA_VERSION, "corridor_id": CORRIDOR_ID, "anchor_id": a.anchor_id,
                "source": SYNTHETIC_SOURCE, "retrieved_at": isoformat_z(retrieved_at),
                "valid_time": t.astimezone(IST).isoformat(), "valid_time_utc": isoformat_z(t),
                "latitude": a.lat, "longitude": a.lon, "resolved_latitude": a.lat, "resolved_longitude": a.lon,
                "pm2_5_ug_m3": pm,
                "weather": {v: {"value": None, "unit": None} for v in WEATHER_VARS},
                "quality_flag": "missing" if is_missing else "valid",
                "quality_flags": [LOW_SPATIAL_RESOLUTION, "synthetic-fixture"] + (["pm25_missing:null"] if is_missing else []),
                "model_domain": MODEL_DOMAIN, "resolution": MODEL_RESOLUTION,
            })
    return out
