"""Open-Meteo normalizer + (optional) fetcher for the masterplan's normalized time-series contract.

Endpoints (see https://open-meteo.com/en/docs/air-quality-api and https://open-meteo.com/en/docs):
  air quality: https://air-quality-api.open-meteo.com/v1/air-quality   hourly=pm2_5  past_days=0..92  forecast_days=0..7
  weather:     https://api.open-meteo.com/v1/forecast                   hourly=temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,pressure_msl

The global CAMS product is ~0.4 deg (~45 km), natively 3-hourly. Past days are ARCHIVED PROVIDER FORECASTS, not observations.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WX_URL = "https://api.open-meteo.com/v1/forecast"
WX_VARS = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m", "pressure_msl"]

# Bandra West -> Goregaon West corridor anchors (nearby anchors may resolve to the SAME model cell - check `cell_note`)
DEFAULT_ANCHORS = [
    ("A01", 19.0596, 72.8295),  # Bandra West
    ("A02", 19.1136, 72.8697),  # Andheri
    ("A03", 19.1663, 72.8526),  # Goregaon West
]


def _local_to_utc(times: list[str], utc_offset_seconds: int) -> pd.DatetimeIndex:
    tz = timezone(timedelta(seconds=utc_offset_seconds))
    return pd.DatetimeIndex([datetime.fromisoformat(t).replace(tzinfo=tz).astimezone(timezone.utc) for t in times])


def normalize_payloads(aq: dict, wx: dict, anchor_id: str, retrieved_at: datetime) -> pd.DataFrame:
    """Merge one air-quality payload and one weather payload into the normalized contract. Missing values stay NaN."""
    for name, p in (("air-quality", aq), ("weather", wx)):
        if "hourly" not in p or "time" not in p["hourly"]:
            raise ValueError(f"{name} payload has no hourly.time")
    aq_t = _local_to_utc(aq["hourly"]["time"], int(aq.get("utc_offset_seconds", 0)))
    wx_t = _local_to_utc(wx["hourly"]["time"], int(wx.get("utc_offset_seconds", 0)))
    a = pd.DataFrame({"valid_time": aq_t, "pm2_5_ug_m3": pd.to_numeric(pd.Series(aq["hourly"].get("pm2_5", [None] * len(aq_t))), errors="coerce").to_numpy()})
    w = pd.DataFrame({"valid_time": wx_t, **{c: pd.to_numeric(pd.Series(wx["hourly"].get(c, [None] * len(wx_t))), errors="coerce").to_numpy() for c in WX_VARS}})
    df = a.merge(w, on="valid_time", how="left")
    df["anchor_id"] = anchor_id
    df["latitude"] = aq.get("latitude")
    df["longitude"] = aq.get("longitude")
    df["source"] = "open-meteo-cams"
    df["data_kind"] = "provider_archived_forecast"
    df["retrieved_at"] = retrieved_at.astimezone(timezone.utc).isoformat()
    df["model_domain"] = "cams-global (~45 km, 3-hourly native)"
    df["quality_flag"] = df["pm2_5_ug_m3"].apply(lambda v: "missing" if pd.isna(v) else "valid")
    df.loc[df["pm2_5_ug_m3"] < 0, ["pm2_5_ug_m3", "quality_flag"]] = [float("nan"), "missing"]
    return df


def fetch_anchor(anchor_id: str, lat: float, lon: float, past_days: int = 92, forecast_days: int = 5, timeout: float = 30.0) -> pd.DataFrame:  # pragma: no cover - network
    import requests

    common = {"latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata", "past_days": past_days, "forecast_days": forecast_days}
    aq = requests.get(AQ_URL, params={**common, "hourly": "pm2_5"}, timeout=timeout)
    aq.raise_for_status()
    wx = requests.get(WX_URL, params={**common, "hourly": ",".join(WX_VARS)}, timeout=timeout)
    wx.raise_for_status()
    return normalize_payloads(aq.json(), wx.json(), anchor_id, datetime.now(timezone.utc))
