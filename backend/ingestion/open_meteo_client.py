"""Minimal, dependency-free Open-Meteo client with bounded exponential backoff.

Uses only the standard library so the Lambda package needs no third-party code.
Source: Rahul's ingestion/open_meteo_client.py (unchanged logic).
`http_get` and `sleep` are injectable for deterministic tests.
"""
from __future__ import annotations

import json
import random
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Sequence

from ..config import (AIR_QUALITY_URL, MODEL_DOMAIN, TIMEZONE, WEATHER_URL, WEATHER_VARS, Anchor, Settings)
from .validators import MalformedResponseError, validate_hourly_payload


class OpenMeteoError(Exception):
    pass


class OpenMeteoTimeout(OpenMeteoError):
    pass


class OpenMeteoHTTPError(OpenMeteoError):
    def __init__(self, status: int, message: str = ""):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


HttpGet = Callable[[str, float], tuple[int, dict, bytes]]


def default_http_get(url: str, timeout: float) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "hawa-mode-collector/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - fixed https endpoints
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read() or b""
    except (socket.timeout, TimeoutError) as e:
        raise OpenMeteoTimeout(str(e)) from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise OpenMeteoTimeout(str(e.reason)) from e
        raise OpenMeteoError(f"connection error: {e.reason}") from e


@dataclass
class FetchResult:
    payload: list | dict
    url: str
    status: int
    attempts: int
    retrieved_at: datetime


def fetch_json(url: str, *, http_get: HttpGet | None = None, timeout: float = 8.0, max_retries: int = 2,
               base_delay: float = 1.0, max_delay: float = 10.0, sleep: Callable[[float], None] = time.sleep,
               jitter: Callable[[], float] = random.random) -> FetchResult:
    """GET + JSON-decode with bounded retries on timeout/connection/429/5xx. 4xx (other than 429) fail fast."""
    http_get = http_get or default_http_get
    last: Exception | None = None
    for attempt in range(max_retries + 1):
        retry_after = None
        try:
            status, headers, body = http_get(url, timeout)
            if status == 200:
                try:
                    payload = json.loads(body)
                except (ValueError, UnicodeDecodeError) as exc:
                    raise MalformedResponseError("response is not valid JSON") from exc
                return FetchResult(payload, url, status, attempt + 1, datetime.now(timezone.utc))
            if status == 429 or status >= 500:
                last = OpenMeteoHTTPError(status, body[:200].decode("utf-8", "replace"))
                ra = {k.lower(): v for k, v in headers.items()}.get("retry-after")
                try:
                    retry_after = float(ra) if ra is not None else None
                except ValueError:
                    retry_after = None
            else:
                raise OpenMeteoHTTPError(status, body[:200].decode("utf-8", "replace"))
        except (OpenMeteoTimeout, OpenMeteoError) as exc:
            if isinstance(exc, OpenMeteoHTTPError):
                raise
            last = exc
        if attempt < max_retries:
            delay = min(max_delay, base_delay * (2 ** attempt)) + jitter() * base_delay * 0.25
            if retry_after is not None:
                delay = min(max_delay, max(delay, retry_after))
            sleep(delay)
    raise last if last is not None else OpenMeteoError("request failed without a recorded error")


def build_url(base: str, params: dict) -> str:
    return f"{base}?{urllib.parse.urlencode(params, safe=',')}"


def _common(anchors: Sequence[Anchor], s: Settings) -> dict:
    return {
        "latitude": ",".join(str(a.lat) for a in anchors),
        "longitude": ",".join(str(a.lon) for a in anchors),
        "timezone": TIMEZONE,
        "forecast_days": s.forecast_days,
        "past_days": s.past_days,
    }


def air_quality_request(anchors: Sequence[Anchor], s: Settings) -> tuple[str, dict]:
    params = {**_common(anchors, s), "hourly": "pm2_5", "domains": MODEL_DOMAIN}
    return build_url(AIR_QUALITY_URL, params), params


def weather_request(anchors: Sequence[Anchor], s: Settings) -> tuple[str, dict]:
    params = {**_common(anchors, s), "hourly": ",".join(WEATHER_VARS)}
    return build_url(WEATHER_URL, params), params


def fetch_and_validate(kind: str, anchors: Sequence[Anchor], s: Settings, *, http_get: HttpGet | None = None,
                       sleep: Callable[[float], None] = time.sleep) -> tuple[FetchResult, dict]:
    """Fetch one provider (kind = 'air_quality' | 'weather') for all anchors and validate each location object."""
    url, params = (air_quality_request if kind == "air_quality" else weather_request)(anchors, s)
    required = ("pm2_5",) if kind == "air_quality" else WEATHER_VARS
    res = fetch_json(url, http_get=http_get, timeout=s.http_timeout_s, max_retries=s.http_max_retries,
                     base_delay=s.http_base_delay_s, max_delay=s.http_max_delay_s, sleep=sleep)
    payload = res.payload
    locations = payload if isinstance(payload, list) else [payload]
    if len(locations) != len(anchors):
        raise MalformedResponseError(f"expected {len(anchors)} locations, got {len(locations)}")
    for loc in locations:
        validate_hourly_payload(loc, required)
    res.payload = locations
    return res, params
