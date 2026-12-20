"""Dataset construction for the PM2.5 forecasting experiment.

Design rules (see docs/forecasting_methodology.md):
* Every feature for an origin time t uses information available at or before t only.
* The hourly grid is rebuilt explicitly (reindex), so lag-k means "k hours earlier", never "k rows earlier".
* Rows whose target or persistence input is missing are dropped and COUNTED, never imputed.
* Missing *feature* values are handled by an imputer fitted on training data only (inside the model pipeline).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

LEADS: tuple[int, ...] = (1, 2, 3, 4, 5, 6)
LAGS: tuple[int, ...] = (1, 2, 3, 6)
WEATHER_COLS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "pressure_msl",
]
REQUIRED_COLUMNS = ["valid_time", "anchor_id", "pm2_5_ug_m3", *WEATHER_COLS]
FEATURE_COLUMNS = [
    "pm25_t0",
    "pm25_lag1",
    "pm25_lag2",
    "pm25_lag3",
    "pm25_lag6",
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_dir_sin",
    "wind_dir_cos",
    "pressure_msl",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "lead_time_h",
]
# Hours relative to the forecast origin at which each feature was observed. Must all be <= 0.
FEATURE_AVAILABILITY_OFFSET_H: dict[str, int] = {
    "pm25_t0": 0,
    "pm25_lag1": -1,
    "pm25_lag2": -2,
    "pm25_lag3": -3,
    "pm25_lag6": -6,
    **{c: 0 for c in FEATURE_COLUMNS if c not in {"pm25_t0", "pm25_lag1", "pm25_lag2", "pm25_lag3", "pm25_lag6"}},
}


@dataclass
class DataAudit:
    n_input_rows: int
    n_hourly_grid_rows: int
    n_missing_pm25: int
    n_missing_weather_cells: int
    n_duplicate_timestamps_dropped: int
    n_negative_pm25_set_missing: int
    n_samples_built: int
    n_dropped_missing_target: int
    n_dropped_missing_persistence_input: int
    n_feature_cells_missing_after_build: int
    start: str
    end: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def generate_synthetic_series(
    days: int = 90,
    seed: int = 42,
    anchor_id: str = "A03",
    start: str = "2026-09-20T00:00:00+05:30",
    latitude: float = 19.0596,
    longitude: float = 72.8295,
    missing_rate: float = 0.015,
) -> pd.DataFrame:
    """SYNTHETIC PM2.5 + weather series for tests/demo. NOT real Mumbai data.

    It imitates the *shape* of a coarse global-model product: a 3-hourly native series linearly
    interpolated to hourly, a diurnal cycle, AR(1) persistence, a negative wind effect and missing values.
    A model beating persistence here says NOTHING about real-world skill.
    """
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp(start).tz_convert("UTC")
    n3 = days * 8 + 1
    t3 = t0 + pd.to_timedelta(np.arange(n3) * 3, unit="h")
    hod = ((np.arange(n3) * 3) % 24).astype(float)

    def ar1(phi: float, sigma: float) -> np.ndarray:
        x = np.zeros(n3)
        for k in range(1, n3):
            x[k] = phi * x[k - 1] + rng.normal(0, sigma)
        return x

    wind = np.clip(np.exp(1.1 + 0.5 * ar1(0.9, 0.35)), 0.3, 25.0)
    temp = 27 + 4 * np.sin(2 * np.pi * (hod - 9) / 24) + ar1(0.97, 0.25)
    hum = np.clip(75 - 2.2 * (temp - 27) + rng.normal(0, 3, n3), 25, 99)
    pres = 1008 + ar1(0.98, 0.4)
    wdir = (200 + np.cumsum(rng.normal(0, 12, n3))) % 360
    pm = 48 + 14 * np.sin(2 * np.pi * (hod - 4) / 24) + ar1(0.93, 6.0) - 2.5 * (wind - 3) + 0.15 * (hum - 70)
    pm = np.clip(pm, 3.0, None)

    df3 = pd.DataFrame(
        {
            "pm2_5_ug_m3": pm,
            "temperature_2m": temp,
            "relative_humidity_2m": hum,
            "wind_speed_10m": wind,
            "wind_direction_10m": np.unwrap(np.deg2rad(wdir)),
            "pressure_msl": pres,
        },
        index=t3,
    )
    hourly = df3.reindex(pd.date_range(t3[0], t3[-1], freq="1h")).interpolate("time")
    hourly["wind_direction_10m"] = np.rad2deg(hourly["wind_direction_10m"]) % 360

    n = len(hourly)
    pm_arr = hourly["pm2_5_ug_m3"].to_numpy().copy()
    pm_arr[rng.random(n) < missing_rate] = np.nan
    gap_start = int(n * 0.55)
    pm_arr[gap_start : gap_start + 10] = np.nan  # a 10-hour outage
    hourly["pm2_5_ug_m3"] = pm_arr
    for col in WEATHER_COLS:
        arr = hourly[col].to_numpy().copy()
        arr[rng.random(n) < missing_rate / 2] = np.nan
        hourly[col] = arr

    out = hourly.reset_index(names="valid_time")
    out["anchor_id"] = anchor_id
    out["latitude"] = latitude
    out["longitude"] = longitude
    out["source"] = "SYNTHETIC-DEMO"
    out["data_kind"] = "synthetic"
    out["retrieved_at"] = t0.isoformat()
    out["quality_flag"] = np.where(out["pm2_5_ug_m3"].isna(), "missing", "valid")
    return out


def load_normalized_csv(path: str | Path) -> pd.DataFrame:
    """Load the masterplan's normalized time-series contract (valid_time, anchor_id, pm2_5_ug_m3, weather...)."""
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {missing}")
    return normalize_frame(df)


def normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    ts = pd.to_datetime(df["valid_time"], errors="coerce")
    if ts.isna().any():
        raise ValueError("valid_time contains unparseable timestamps")
    if ts.dt.tz is None:
        # The masterplan contract stores valid_time in Asia/Kolkata. Make the assumption explicit.
        ts = ts.dt.tz_localize("Asia/Kolkata")
    df["valid_time"] = ts.dt.tz_convert("UTC")
    if "data_kind" not in df.columns:
        df["data_kind"] = "unspecified"
    if "source" not in df.columns:
        df["source"] = "unspecified"
    return df


def build_supervised(
    df: pd.DataFrame, leads: tuple[int, ...] = LEADS
) -> tuple[pd.DataFrame, DataAudit]:
    """Return a long-format sample table (one row per origin x lead) plus a data audit."""
    df = normalize_frame(df) if df["valid_time"].dt.tz is None else df.copy()
    n_in = len(df)
    pieces: list[pd.DataFrame] = []
    n_dup = n_neg = n_grid = n_miss_pm = n_miss_w = 0

    for anchor, g in df.groupby("anchor_id", sort=True):
        g = g.sort_values("valid_time")
        dup = g["valid_time"].duplicated(keep="last")
        n_dup += int(dup.sum())
        g = g.loc[~dup].set_index("valid_time")
        pm = g["pm2_5_ug_m3"].astype(float)
        neg = pm < 0
        n_neg += int(neg.sum())
        pm = pm.mask(neg)  # negative concentrations are physically invalid -> missing, not zero
        full = pd.date_range(g.index.min(), g.index.max(), freq="1h")
        g = g.reindex(full)
        pm = pm.reindex(full)
        n_grid += len(full)
        n_miss_pm += int(pm.isna().sum())
        n_miss_w += int(g[WEATHER_COLS].isna().sum().sum())

        base = pd.DataFrame(index=full)
        base["pm25_t0"] = pm
        for k in LAGS:
            base[f"pm25_lag{k}"] = pm.shift(k)
        for c in ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "pressure_msl"):
            base[c] = g[c].astype(float)
        wd = np.deg2rad(g["wind_direction_10m"].astype(float))
        base["wind_dir_sin"] = np.sin(wd)
        base["wind_dir_cos"] = np.cos(wd)
        local = full.tz_convert("Asia/Kolkata")
        base["hour_sin"] = np.sin(2 * np.pi * local.hour / 24)
        base["hour_cos"] = np.cos(2 * np.pi * local.hour / 24)
        base["dow_sin"] = np.sin(2 * np.pi * local.dayofweek / 7)
        base["dow_cos"] = np.cos(2 * np.pi * local.dayofweek / 7)

        for h in leads:
            part = base.copy()
            part["lead_time_h"] = float(h)
            part["target"] = pm.shift(-h)
            part["target_time"] = full + pd.Timedelta(hours=h)
            part["origin_time"] = full
            part["anchor_id"] = anchor
            pieces.append(part)

    long = pd.concat(pieces, ignore_index=True)
    n_built = len(long)
    drop_target = long["target"].isna()
    drop_persist = long["pm25_t0"].isna() & ~drop_target
    n_drop_t = int(drop_target.sum())
    n_drop_p = int(drop_persist.sum())
    long = long.loc[~(drop_target | long["pm25_t0"].isna())].reset_index(drop=True)
    long = long.sort_values(["origin_time", "anchor_id", "lead_time_h"]).reset_index(drop=True)

    audit = DataAudit(
        n_input_rows=n_in,
        n_hourly_grid_rows=n_grid,
        n_missing_pm25=n_miss_pm,
        n_missing_weather_cells=n_miss_w,
        n_duplicate_timestamps_dropped=n_dup,
        n_negative_pm25_set_missing=n_neg,
        n_samples_built=n_built,
        n_dropped_missing_target=n_drop_t,
        n_dropped_missing_persistence_input=n_drop_p,
        n_feature_cells_missing_after_build=int(long[FEATURE_COLUMNS].isna().sum().sum()),
        start=str(df["valid_time"].min()),
        end=str(df["valid_time"].max()),
    )
    return long, audit
