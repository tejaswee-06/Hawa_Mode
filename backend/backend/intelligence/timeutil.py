from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def parse_dt(value: str | datetime) -> datetime:
    """Parse an ISO-8601 string / datetime into an aware UTC datetime. Naive input is rejected
    because silently guessing a timezone would corrupt segment arrival-time alignment."""
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError("timestamp must include a UTC offset (e.g. 2026-12-20T08:00:00+05:30)")
    return value.astimezone(timezone.utc)


def to_ist_iso(value: datetime) -> str:
    return value.astimezone(IST).isoformat()
