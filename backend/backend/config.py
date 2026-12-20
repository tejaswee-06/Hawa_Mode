"""Central configuration for the integrated Hawa Mode backend.

Every environment-specific value comes from environment variables (optionally loaded
from a local `.env` file). No credential, account id or resource name is hardcoded.
Defaults are safe for local operation without AWS.

Source: merged from Rahul's `backend/config.py` (corridor, anchors, provider
settings) and Tejaswee's `.env.example` (route API settings).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------- corridor
CORRIDOR_ID = "BANDRA_GOREGAON"
SOURCE_LABEL = "open-meteo-cams"
SCHEMA_VERSION = "1.0"
TIMEZONE = "Asia/Kolkata"
IST_OFFSET_SECONDS = 19800  # +05:30

# Approximate corridor endpoints (WGS84, lat/lon). Used for graph extraction,
# graph validation, anchors and the named locations of the API.
ORIGIN = (19.0596, 72.8295)       # Bandra West
DESTINATION = (19.1650, 72.8450)  # Goregaon West

# Named locations accepted by POST /route/compare (approximate locality points).
# Ordered south -> north along the corridor. Every point is an APPROXIMATE locality centre;
# the server still rejects any point more than HAWA_MAX_SNAP_M from the loaded road graph,
# so a locality outside a smaller (e.g. fixture) graph is refused rather than guessed.
NAMED_LOCATIONS: dict[str, tuple[float, float]] = {
    "bandra west": ORIGIN,
    "khar west": (19.0710, 72.8360),
    "santacruz west": (19.0820, 72.8370),
    "vile parle west": (19.1000, 72.8400),
    "juhu": (19.1070, 72.8270),
    "andheri west": (19.1200, 72.8460),
    "jogeshwari west": (19.1360, 72.8440),
    "goregaon west": DESTINATION,
}

# Spoken / informal names the voice assistant and the API accept for the localities above.
LOCATION_ALIASES: dict[str, str] = {
    "bandra": "bandra west", "bandra w": "bandra west", "bandra station": "bandra west",
    "khar": "khar west", "santacruz": "santacruz west", "santa cruz": "santacruz west",
    "vile parle": "vile parle west", "parle": "vile parle west", "juhu beach": "juhu",
    "andheri": "andheri west", "jogeshwari": "jogeshwari west",
    "goregaon": "goregaon west", "goregaon w": "goregaon west",
}


def resolve_location_name(name: str | None) -> str | None:
    """Normalise a user/voice location name to a NAMED_LOCATIONS key, or None if unknown."""
    key = " ".join(str(name or "").strip().lower().replace("(", " ").replace(")", " ").replace(",", " ").split())
    if key in NAMED_LOCATIONS:
        return key
    if key in LOCATION_ALIASES:
        return LOCATION_ALIASES[key]
    for suffix in (" mumbai", " (w)", " w"):
        if key.endswith(suffix) and key[: -len(suffix)].strip() in NAMED_LOCATIONS | LOCATION_ALIASES:
            base = key[: -len(suffix)].strip()
            return base if base in NAMED_LOCATIONS else LOCATION_ALIASES[base]
    return None

# Documented model limitation (Open-Meteo documentation; NOT returned by the API).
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
PM25_MAX_PLAUSIBLE = 1000.0  # µg/m³; above this the value is flagged "invalid"

OSM_ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0 https://www.openstreetmap.org/copyright"


@dataclass(frozen=True)
class Anchor:
    anchor_id: str
    lat: float
    lon: float


def _build_anchors(n: int = 5) -> tuple[Anchor, ...]:
    out = []
    for i in range(n):
        f = i / (n - 1)
        out.append(Anchor(
            f"A{i + 1:02d}",
            round(ORIGIN[0] + f * (DESTINATION[0] - ORIGIN[0]), 4),
            round(ORIGIN[1] + f * (DESTINATION[1] - ORIGIN[1]), 4),
        ))
    return tuple(out)


# Five evenly spaced anchors along the corridor; A03 is the midpoint.
# With a ~45 km model grid these usually resolve to ONE model cell.
ANCHORS = _build_anchors()


# --------------------------------------------------------------------------- .env
def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader (KEY=VALUE lines). Existing environment variables win."""
    path = path or PROJECT_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else PROJECT_ROOT / p


@dataclass(frozen=True)
class Settings:
    # mode / storage
    data_mode: str                 # "live" (real data) | "fixture" (synthetic, clearly labelled)
    storage_backend: str           # "local" | "aws"
    data_dir: Path
    graph_path: Path
    sqlite_path: Path
    # AWS (only used when storage_backend == "aws")
    region: str
    bucket: str
    table: str
    graph_s3_key: str
    metric_namespace: str
    metrics_enabled: bool
    # ingestion
    hot_ttl_hours: float
    stale_after_hours: float
    forecast_days: int
    past_days: int
    http_timeout_s: float
    http_max_retries: int
    http_base_delay_s: float
    http_max_delay_s: float
    ingest_on_startup: bool
    ingest_interval_min: float
    # routing / scoring
    max_snap_m: float
    idw_power: float
    uncertainty_tolerance: float   # relative band below which differences are "not meaningful"
    departure_candidates: int
    min_coverage: float
    cors_origins: tuple[str, ...] = field(default_factory=tuple)
    # exposure display (does not change any route ranking)
    ventilation_m3_per_min: float = 0.0125   # simplified inhaled-mass estimate only; index is the primary metric
    # Amazon Bedrock grounded advisory (optional; deterministic fallback otherwise)
    bedrock_enabled: bool = False
    bedrock_model_id: str = ""
    bedrock_timeout_s: float = 8.0
    bedrock_max_tokens: int = 300

    @property
    def bedrock_ready(self) -> bool:
        return self.bedrock_enabled and bool(self.bedrock_model_id)


def get_settings() -> Settings:
    load_dotenv()
    e = os.environ.get
    mode = e("HAWA_DATA_MODE", "live").strip().lower()
    if mode not in {"live", "fixture"}:
        raise ValueError("HAWA_DATA_MODE must be 'live' or 'fixture'")
    backend = e("HAWA_STORAGE_BACKEND", "local").strip().lower()
    if backend not in {"local", "aws"}:
        raise ValueError("HAWA_STORAGE_BACKEND must be 'local' or 'aws'")
    data_dir = _path(e("HAWA_DATA_DIR", "data"))
    if mode == "fixture":
        # Fixture mode ALWAYS uses separate fixture paths, so synthetic data can never be
        # written into (or read from) the live snapshot store, whatever .env says.
        graph_path = _path(e("HAWA_FIXTURE_GRAPH_PATH", "data/fixtures/graph_FIXTURE/graph.json"))
        sqlite_path = _path(e("HAWA_FIXTURE_SQLITE_PATH", "data/fixture_snapshots.sqlite3"))
    else:
        graph_path = _path(e("HAWA_GRAPH_PATH", "data/graph/graph.json"))
        sqlite_path = _path(e("HAWA_SQLITE_PATH", "data/hawa_snapshots.sqlite3"))
    return Settings(
        data_mode=mode,
        storage_backend=backend,
        data_dir=data_dir,
        graph_path=graph_path,
        sqlite_path=sqlite_path,
        region=e("HAWA_REGION", e("AWS_REGION", "ap-south-1")),
        bucket=e("HAWA_BUCKET", "hawa-mode-team-twopointers-2026"),
        table=e("HAWA_TABLE", "hawa-mode-env-snapshots"),
        graph_s3_key=e("HAWA_GRAPH_S3_KEY", "graphs/latest/graph.json"),
        metric_namespace=e("HAWA_METRIC_NAMESPACE", "HawaMode/Ingestion"),
        metrics_enabled=_bool(e("HAWA_METRICS_ENABLED", "false")),
        hot_ttl_hours=float(e("HAWA_HOT_TTL_HOURS", "72")),
        stale_after_hours=float(e("HAWA_STALE_AFTER_HOURS", "6")),
        forecast_days=int(e("HAWA_FORECAST_DAYS", "2")),
        past_days=int(e("HAWA_PAST_DAYS", "1")),
        http_timeout_s=float(e("HAWA_HTTP_TIMEOUT_S", "15")),
        http_max_retries=int(e("HAWA_HTTP_MAX_RETRIES", "2")),
        http_base_delay_s=float(e("HAWA_HTTP_BASE_DELAY_S", "1")),
        http_max_delay_s=float(e("HAWA_HTTP_MAX_DELAY_S", "10")),
        ingest_on_startup=_bool(e("HAWA_INGEST_ON_STARTUP", "true")),
        ingest_interval_min=float(e("HAWA_INGEST_INTERVAL_MIN", "60")),
        max_snap_m=float(e("HAWA_MAX_SNAP_M", "1000")),
        idw_power=float(e("HAWA_IDW_POWER", "2")),
        uncertainty_tolerance=float(e("HAWA_UNCERTAINTY_TOLERANCE", "0.10")),
        departure_candidates=int(e("HAWA_DEPARTURE_CANDIDATES", "6")),
        min_coverage=float(e("HAWA_MIN_COVERAGE", "0.8")),
        cors_origins=tuple(o.strip() for o in e("HAWA_CORS_ORIGINS", "*").split(",") if o.strip()),
        ventilation_m3_per_min=float(e("HAWA_VENTILATION_M3_PER_MIN", "0.0125")),
        bedrock_enabled=_bool(e("HAWA_ENABLE_BEDROCK", "false")),
        bedrock_model_id=e("BEDROCK_MODEL_ID", "").strip(),
        bedrock_timeout_s=float(e("BEDROCK_TIMEOUT_S", "8")),
        bedrock_max_tokens=int(float(e("BEDROCK_MAX_TOKENS", "300"))),
    )
