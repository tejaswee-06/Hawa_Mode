"""Central configuration for the HAWA MODE data pipeline (Rahul's workstreams).

Everything environment-specific comes from environment variables so no resource
name, credential or account id is hardcoded. Defaults are safe for local/mocked use.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

CORRIDOR_ID = "BANDRA_GOREGAON"
SOURCE_LABEL = "open-meteo-cams"
SCHEMA_VERSION = "1.0"
TIMEZONE = "Asia/Kolkata"
IST_OFFSET_SECONDS = 19800  # +05:30

# Approximate corridor endpoints (WGS84). Used for graph extraction + anchors.
ORIGIN = (19.0596, 72.8295)       # Bandra West  (lat, lon)
DESTINATION = (19.1650, 72.8450)  # Goregaon West (lat, lon)

# Documented model limitation (Open-Meteo docs, not returned in the API response).
MODEL_DOMAIN = "cams_global"
MODEL_RESOLUTION = {
    "spatial_km_approx": 45,
    "temporal": "3-hourly native, served hourly",
    "provenance": "Open-Meteo documentation; not returned in the API response",
}
SPATIAL_LIMITATION_FLAG = "low-spatial-resolution"

AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_VARS = (
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "pressure_msl",
)
PM25_MAX_PLAUSIBLE = 1000.0  # ug/m3; above this we flag "invalid" rather than trust it


@dataclass(frozen=True)
class Anchor:
    anchor_id: str
    lat: float
    lon: float


def _build_anchors(n: int = 5) -> tuple[Anchor, ...]:
    out = []
    for i in range(n):
        f = i / (n - 1)
        out.append(
            Anchor(
                f"A{i + 1:02d}",
                round(ORIGIN[0] + f * (DESTINATION[0] - ORIGIN[0]), 4),
                round(ORIGIN[1] + f * (DESTINATION[1] - ORIGIN[1]), 4),
            )
        )
    return tuple(out)


# Five evenly spaced anchors along the corridor; A03 is the midpoint.
# NOTE: with a ~45 km model grid these will usually resolve to ONE model cell.
ANCHORS = _build_anchors()


@dataclass(frozen=True)
class Settings:
    region: str
    bucket: str
    table: str
    metric_namespace: str
    hot_ttl_hours: float
    stale_after_hours: float
    forecast_days: int
    past_days: int
    http_timeout_s: float
    http_max_retries: int
    http_base_delay_s: float
    http_max_delay_s: float
    metrics_enabled: bool


def get_settings() -> Settings:
    e = os.environ.get
    return Settings(
        region=e("HAWA_REGION", e("AWS_REGION", "ap-south-1")),
        bucket=e("HAWA_BUCKET", "hawa-mode-dev"),
        table=e("HAWA_TABLE", "hawa-mode-env-snapshots"),
        metric_namespace=e("HAWA_METRIC_NAMESPACE", "HawaMode/Ingestion"),
        hot_ttl_hours=float(e("HAWA_HOT_TTL_HOURS", "6")),
        stale_after_hours=float(e("HAWA_STALE_AFTER_HOURS", "3")),
        forecast_days=int(e("HAWA_FORECAST_DAYS", "2")),
        past_days=int(e("HAWA_PAST_DAYS", "0")),
        http_timeout_s=float(e("HAWA_HTTP_TIMEOUT_S", "8")),
        http_max_retries=int(e("HAWA_HTTP_MAX_RETRIES", "2")),
        http_base_delay_s=float(e("HAWA_HTTP_BASE_DELAY_S", "1")),
        http_max_delay_s=float(e("HAWA_HTTP_MAX_DELAY_S", "10")),
        metrics_enabled=e("HAWA_METRICS_ENABLED", "true").lower() == "true",
    )
