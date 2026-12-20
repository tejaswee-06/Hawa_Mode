"""Download Mumbai CPCB CAAQM PM2.5 observations from the XKDR India Air Quality API.

The API data are published as received from monitoring networks. This module does not
interpolate, gap-fill, smooth, calibrate, or silently remove outliers. It only normalizes
schema, timestamps, units, and duplicate station-hour rows for the Hawa Mode pipeline.

API documentation: https://airquality.xkdr.org/v1/docs
Source/attribution: XKDR Forum, CPCB CAAQM network; CC BY 4.0.
"""
from __future__ import annotations

import io
import json
import math
import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

BASE_URL = "https://airquality.xkdr.org"
IST = "Asia/Kolkata"

# Approximate discovery envelope around the Bandra–Goregaon proof corridor.
# This is a station-selection envelope, not a claim that monitors lie on every road.
DEFAULT_BBOX = {
    "west": 72.75,
    "south": 18.95,
    "east": 73.00,
    "north": 19.25,
}

ANCHORS = [
    (19.0596, 72.8295),  # Bandra West
    (19.1136, 72.8697),  # Andheri
    (19.1663, 72.8526),  # Goregaon West
]

WEATHER_COLUMNS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "pressure_msl",
]


def load_dotenv(root: Path) -> None:
    """Load KEY=VALUE pairs from root/.env without overriding process env vars."""
    env_file = root / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _headers(api_key: str) -> dict[str, str]:
    if not api_key or not api_key.strip():
        raise ValueError("XKDR_API_KEY is missing. Add it to the project's .env file; never paste it into chat/GitHub.")
    return {"Authorization": f"Bearer {api_key.strip()}", "Accept": "text/csv, application/json"}


def _request_csv(
    session: requests.Session,
    endpoint: str,
    params: dict[str, Any],
    headers: dict[str, str],
    timeout: int = 90,
    retries: int = 3,
) -> pd.DataFrame:
    """Request a CSV response, surfacing API errors and truncation explicitly."""
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = session.get(
                f"{BASE_URL}{endpoint}",
                params={**params, "format": "csv"},
                headers=headers,
                timeout=timeout,
            )
            if response.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            if response.status_code == 401:
                raise PermissionError("XKDR rejected the API key (HTTP 401). Recheck .env -> XKDR_API_KEY.")
            if response.status_code == 403:
                raise PermissionError("XKDR returned HTTP 403. Confirm this is your own key, not the limited demo key.")
            response.raise_for_status()
            body = response.text.strip()
            if not body:
                return pd.DataFrame()
            if body.startswith("{"):
                try:
                    payload = response.json()
                except ValueError:
                    payload = {"error": "unknown", "detail": body[:500]}
                if isinstance(payload, dict) and payload.get("error"):
                    raise RuntimeError(f"XKDR API error: {payload.get('error')} — {payload.get('detail', '')}")
            if response.headers.get("X-Truncated", "false").lower() == "true":
                raise RuntimeError(
                    "XKDR truncated this response. The downloader requests one station/year at a time; "
                    "reduce the date span or inspect the API row limit."
                )
            return pd.read_csv(io.StringIO(response.text))
        except (PermissionError, RuntimeError):
            raise
        except Exception as exc:  # network/temporary response errors
            last_error = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"XKDR request failed after {retries} attempts: {last_error}")


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def _parse_parameters(value: Any) -> set[str]:
    if isinstance(value, (list, tuple, set)):
        vals = value
    else:
        text = str(value or "")
        try:
            parsed = json.loads(text)
            vals = parsed if isinstance(parsed, list) else [text]
        except (json.JSONDecodeError, TypeError):
            vals = text.replace("[", "").replace("]", "").replace('"', "").split(",")
    return {str(v).strip().lower().replace(" ", "") for v in vals if str(v).strip()}


def select_corridor_stations(
    stations: pd.DataFrame,
    bbox: dict[str, float] | None = None,
    max_anchor_distance_km: float = 12.0,
) -> pd.DataFrame:
    """Keep PM2.5-capable stations in the corridor envelope and near a corridor anchor."""
    bbox = bbox or DEFAULT_BBOX
    df = stations.copy()
    required = {"station_id", "latitude", "longitude"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"XKDR station registry is missing required columns: {sorted(missing)}")
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df = df.dropna(subset=["station_id", "latitude", "longitude"])
    df = df[
        df["longitude"].between(bbox["west"], bbox["east"])
        & df["latitude"].between(bbox["south"], bbox["north"])
    ].copy()

    if "parameters" in df.columns:
        mask = df["parameters"].apply(lambda x: "pm2.5" in _parse_parameters(x) or "pm25" in _parse_parameters(x))
        # Only apply the capability filter if the registry provided any non-empty parameter metadata.
        if mask.any():
            df = df[mask].copy()

    distances: list[float] = []
    for row in df.itertuples(index=False):
        d = min(_haversine_km(float(row.latitude), float(row.longitude), a_lat, a_lon) for a_lat, a_lon in ANCHORS)
        distances.append(d)
    df["nearest_corridor_anchor_km"] = distances
    df = df[df["nearest_corridor_anchor_km"] <= max_anchor_distance_km].copy()
    return df.sort_values(["nearest_corridor_anchor_km", "station_name" if "station_name" in df.columns else "station_id"]).reset_index(drop=True)


def _normalize_timestamp(values: pd.Series) -> pd.Series:
    ts = pd.to_datetime(values, errors="coerce")
    if ts.isna().any():
        bad = int(ts.isna().sum())
        raise ValueError(f"XKDR response contains {bad} unparseable collected_at timestamps")
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize(IST, ambiguous="NaT", nonexistent="NaT")
    else:
        ts = ts.dt.tz_convert(IST)
    if ts.isna().any():
        raise ValueError("XKDR timestamps contain ambiguous/nonexistent local times")
    return ts


def normalize_measurements(raw: pd.DataFrame, stations: pd.DataFrame, retrieved_at: datetime | None = None) -> pd.DataFrame:
    """Convert raw CPCB PM2.5 rows to the Shreya forecasting contract (weather remains null)."""
    if raw.empty:
        return pd.DataFrame()
    required = {"station_id", "parameter_name", "collected_at", "value"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"XKDR measurement response is missing columns: {sorted(missing)}")

    df = raw.copy()
    df["parameter_name"] = df["parameter_name"].astype(str).str.strip().str.upper().str.replace(" ", "", regex=False)
    df = df[df["parameter_name"].isin({"PM2.5", "PM25"})].copy()
    if df.empty:
        return pd.DataFrame()

    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    unit = df["unit"].astype(str).str.lower().str.replace("μ", "µ", regex=False) if "unit" in df.columns else pd.Series("µg/m³", index=df.index)
    mg_mask = unit.str.contains("mg", na=False)
    df.loc[mg_mask, "value"] = df.loc[mg_mask, "value"] * 1000.0
    df["valid_time"] = _normalize_timestamp(df["collected_at"])
    df["negative_value_flag"] = df["value"] < 0
    df.loc[df["negative_value_flag"], "value"] = np.nan

    meta_cols = [c for c in ["station_id", "station_name", "latitude", "longitude"] if c in stations.columns]
    meta = stations[meta_cols].drop_duplicates("station_id")
    df = df.merge(meta, on="station_id", how="left", suffixes=("", "_station"))
    if "latitude_station" in df.columns:
        df["latitude"] = df["latitude"].fillna(df["latitude_station"])
        df = df.drop(columns=["latitude_station"])
    if "longitude_station" in df.columns:
        df["longitude"] = df["longitude"].fillna(df["longitude_station"])
        df = df.drop(columns=["longitude_station"])
    if "station_name_station" in df.columns:
        df["station_name"] = df["station_name"].fillna(df["station_name_station"])
        df = df.drop(columns=["station_name_station"])

    # CPCB data are hourly by design, but floor defensively if provider timestamps contain minutes.
    df["valid_time"] = df["valid_time"].dt.floor("h")
    grouped = (
        df.groupby(["station_id", "station_name", "latitude", "longitude", "valid_time"], dropna=False)
        .agg(
            pm2_5_ug_m3=("value", "mean"),
            observation_count=("value", "count"),
            negative_value_rows=("negative_value_flag", "sum"),
        )
        .reset_index()
    )

    retrieved = (retrieved_at or datetime.now().astimezone()).isoformat()
    grouped["valid_time"] = grouped["valid_time"].map(lambda x: x.isoformat())
    grouped["anchor_id"] = grouped["station_id"].astype(str)
    grouped["source"] = "xkdr-cpcb-caaqm"
    grouped["data_kind"] = "observed_cpcb"
    grouped["retrieved_at"] = retrieved
    grouped["quality_flag"] = np.where(grouped["pm2_5_ug_m3"].isna(), "missing_or_invalid", "observed")
    grouped["quality_note"] = "As-published CPCB CAAQM value; no calibration, gap filling or outlier removal performed."
    grouped["unit"] = "µg/m³"
    for col in WEATHER_COLUMNS:
        grouped[col] = np.nan
    return grouped.sort_values(["station_id", "valid_time"]).reset_index(drop=True)


def _iter_year_chunks(start: date, end: date):
    for year in range(start.year, end.year + 1):
        chunk_start = max(start, date(year, 1, 1))
        chunk_end = min(end, date(year, 12, 31))
        if chunk_start <= chunk_end:
            yield chunk_start, chunk_end


def fetch_mumbai_cpcb(
    api_key: str,
    root: Path,
    start_date: str = "2020-01-01",
    end_date: str | None = None,
    max_anchor_distance_km: float = 12.0,
    timeout: int = 90,
) -> dict[str, Any]:
    """Fetch Mumbai corridor station registry + PM2.5 rows, persist raw and normalized data."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date) if end_date else datetime.now().date()
    if start > end:
        raise ValueError("start_date must be on or before end_date")
    headers = _headers(api_key)
    session = requests.Session()

    raw_dir = root / "data" / "cpcb" / "raw" / "xkdr_mumbai"
    processed_dir = root / "data" / "cpcb" / "processed"
    quality_dir = root / "reports" / "data_quality"
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    quality_dir.mkdir(parents=True, exist_ok=True)

    print("[1/4] Reading Mumbai CPCB station registry from XKDR...")
    stations_all = _request_csv(
        session,
        "/v1/stations",
        {"source": "cpcb_caaqm", "state": "Maharashtra", "city": "Mumbai"},
        headers,
        timeout=timeout,
    )
    if stations_all.empty:
        raise RuntimeError("XKDR returned no Mumbai CPCB stations. Check API access and station filters.")
    stations_all.to_csv(raw_dir / "stations_mumbai_registry.csv", index=False)

    print("[2/4] Selecting stations near Bandra–Goregaon corridor...")
    stations = select_corridor_stations(stations_all, max_anchor_distance_km=max_anchor_distance_km)
    if stations.empty:
        raise RuntimeError(
            "No PM2.5 stations fell inside the configured corridor envelope. "
            "Inspect data/raw/xkdr_mumbai/stations_mumbai_registry.csv before widening the search area."
        )
    stations.to_csv(raw_dir / "stations_corridor_selected.csv", index=False)
    print(f"Selected {len(stations)} stations:")
    for row in stations.itertuples(index=False):
        name = getattr(row, "station_name", row.station_id)
        print(f"  - {row.station_id}: {name} ({row.latitude}, {row.longitude}; {row.nearest_corridor_anchor_km:.1f} km from nearest corridor anchor)")

    print("[3/4] Fetching PM2.5 observations by station and year...")
    raw_frames: list[pd.DataFrame] = []
    requests_made = 0
    for station in stations.itertuples(index=False):
        sid = str(station.station_id)
        station_start = start
        station_end = end
        if hasattr(station, "first_seen") and pd.notna(station.first_seen):
            try:
                station_start = max(station_start, date.fromisoformat(str(station.first_seen)[:10]))
            except ValueError:
                pass
        if hasattr(station, "last_seen") and pd.notna(station.last_seen):
            try:
                station_end = min(station_end, date.fromisoformat(str(station.last_seen)[:10]))
            except ValueError:
                pass
        if station_start > station_end:
            continue
        for chunk_start, chunk_end in _iter_year_chunks(station_start, station_end):
            print(f"  {sid}: {chunk_start} to {chunk_end}")
            frame = _request_csv(
                session,
                "/v1/measurements",
                {
                    "source": "cpcb_caaqm",
                    "station": sid,
                    "parameter": "PM2.5",
                    "start": chunk_start.isoformat(),
                    "end": chunk_end.isoformat(),
                    "agg": "raw",
                },
                headers,
                timeout=timeout,
            )
            requests_made += 1
            if not frame.empty:
                raw_frames.append(frame)

    if not raw_frames:
        raise RuntimeError(
            "No PM2.5 measurement rows were returned for selected stations and dates. "
            "Check station availability, first_seen/last_seen and API coverage."
        )
    raw = pd.concat(raw_frames, ignore_index=True)
    raw.to_csv(raw_dir / "pm25_observations_raw.csv", index=False)

    print("[4/4] Normalizing to Hawa Mode forecasting contract and auditing quality...")
    normalized = normalize_measurements(raw, stations)
    if normalized.empty:
        raise RuntimeError("XKDR returned rows, but none were valid PM2.5 records after normalization.")
    out_csv = processed_dir / "mumbai_cpcb_pm25_hourly.csv"
    normalized.to_csv(out_csv, index=False)

    ts = pd.to_datetime(normalized["valid_time"], errors="coerce")
    summary = {
        "source": "XKDR India Air Quality Database / CPCB CAAQM",
        "source_url": "https://airquality.xkdr.org/",
        "api_docs": "https://airquality.xkdr.org/v1/docs",
        "licence": "CC BY 4.0; attribute XKDR Forum and CPCB CAAQM",
        "data_kind": "observed_cpcb",
        "city": "Mumbai",
        "state": "Maharashtra",
        "pollutant": "PM2.5",
        "units": "µg/m³",
        "requested_start": start.isoformat(),
        "requested_end": end.isoformat(),
        "actual_start": str(ts.min()),
        "actual_end": str(ts.max()),
        "stations_selected": int(stations["station_id"].nunique()),
        "rows_raw": int(len(raw)),
        "rows_hourly": int(len(normalized)),
        "valid_pm25_rows": int(normalized["pm2_5_ug_m3"].notna().sum()),
        "missing_or_invalid_pm25_rows": int(normalized["pm2_5_ug_m3"].isna().sum()),
        "duplicate_rows_aggregated": int(len(raw) - len(normalized)),
        "negative_rows": int(normalized["negative_value_rows"].sum()),
        "weather_features_available_from_this_source": False,
        "weather_note": "Weather columns are intentionally null; do not fabricate weather observations. Join only time-aligned measured weather if a verified source is available.",
        "number_of_measurement_requests": requests_made,
        "quality_note": "CPCB network observations as published; preliminary/unvalidated values may occur. No gap filling, calibration or outlier removal performed.",
        "corridor_bbox": DEFAULT_BBOX,
        "station_selection_max_anchor_distance_km": max_anchor_distance_km,
        "output_csv": str(out_csv.relative_to(root)),
    }
    (quality_dir / "xkdr_mumbai_quality_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved normalized observations: {out_csv}")
    print(f"Saved quality report: {quality_dir / 'xkdr_mumbai_quality_report.json'}")
    print(f"Stations: {summary['stations_selected']} | hourly rows: {summary['rows_hourly']} | valid PM2.5: {summary['valid_pm25_rows']}")
    print("NOTE: This is CPCB monitoring data, not street-level measurement at every road edge.")
    return summary
