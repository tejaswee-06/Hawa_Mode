"""THE canonical data contracts shared by every module (single source of truth).

Graph edge schema and environmental record schema originate from Rahul's
`backend/contracts.py`; field names were reconciled with the integration brief
(`quality_flags`, `resolution`) and the masterplan data-quality contract.
"""
from __future__ import annotations

# ------------------------------------------------------------------ graph edges
# Every edge in graph.json / graph.graphml exposes these keys (masterplan section 8).
EDGE_FIELDS = (
    "edge_id", "u", "v", "key", "geometry", "highway", "name", "oneway", "access",
    "maxspeed", "length_m", "speed_kph", "travel_time_s", "road_multiplier",
    "pm25_base_ug_m3", "pm25_edge_ug_m3", "data_quality_flag",
)

# ------------------------------------------------------------------ environment
# Primary per-record quality status.
QUALITY_VALID = "valid"
QUALITY_MISSING = "missing"
QUALITY_STALE = "stale"
QUALITY_FALLBACK = "fallback"
QUALITY_INVALID = "invalid"
QUALITY_FLAGS = (QUALITY_VALID, QUALITY_MISSING, QUALITY_STALE, QUALITY_FALLBACK, QUALITY_INVALID)
# Always-present advisory flag for CAMS global records (~45 km grid).
LOW_SPATIAL_RESOLUTION = "low-spatial-resolution"

# Canonical normalized environmental record. One per (anchor, valid hour).
RECORD_FIELDS = (
    "schema_version",
    "corridor_id",
    "anchor_id",
    "source",              # provider/model label, e.g. "open-meteo-cams"
    "retrieved_at",        # UTC ISO-8601 "Z" timestamp of the HTTP fetch
    "valid_time",          # local Asia/Kolkata ISO-8601 with +05:30
    "valid_time_utc",      # same instant in UTC "Z"
    "latitude",            # requested anchor coordinate
    "longitude",
    "resolved_latitude",   # model-cell coordinate returned by the provider
    "resolved_longitude",
    "pm2_5_ug_m3",         # float >= 0 or None (never 0 for missing)
    "weather",             # {var: {"value": float|None, "unit": str|None}}
    "quality_flag",        # one of QUALITY_FLAGS
    "quality_flags",       # list of detail flags, always includes LOW_SPATIAL_RESOLUTION
    "model_domain",        # e.g. "cams_global"
    "resolution",          # {"spatial_km_approx", "temporal", "provenance"}
)

# Units used across the system.
UNITS = {
    "pm2_5": "µg/m³",
    "exposure_index": "µg·h/m³",
    "distance": "m",
    "duration": "s",
}


def validate_record(rec: dict) -> list[str]:
    """Return a list of contract violations for one canonical record (empty = valid)."""
    problems = [f"missing field {f}" for f in RECORD_FIELDS if f not in rec]
    if problems:
        return problems
    if rec["quality_flag"] not in QUALITY_FLAGS:
        problems.append(f"unknown quality_flag {rec['quality_flag']!r}")
    pm = rec["pm2_5_ug_m3"]
    if pm is not None and (not isinstance(pm, (int, float)) or pm < 0):
        problems.append("pm2_5_ug_m3 must be a non-negative number or null")
    if rec["quality_flag"] == QUALITY_VALID and pm is None:
        problems.append("valid record must carry a pm2_5 value")
    if pm is None and rec["quality_flag"] == QUALITY_VALID:
        problems.append("null pm2_5 cannot be valid")
    if not str(rec["valid_time"]).endswith("+05:30"):
        problems.append("valid_time must be Asia/Kolkata (+05:30)")
    if not str(rec["valid_time_utc"]).endswith("Z"):
        problems.append("valid_time_utc must be UTC 'Z'")
    if not isinstance(rec["quality_flags"], list):
        problems.append("quality_flags must be a list")
    if not isinstance(rec["weather"], dict):
        problems.append("weather must be an object")
    return problems

# DynamoDB hot-cache item attributes (AWS deployment). `record` holds the full canonical record.
DYNAMO_ITEM_FIELDS = ("PK", "SK", "anchorId", "latitude", "longitude", "validTime", "pm25", "weather", "source",
                      "retrievedAt", "expiresAt", "qualityFlag", "record")
