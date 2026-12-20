"""Memory-conscious feature construction for the real Mumbai CPCB PM2.5 series.

Design rules
* One station = one independent history. Lags/rolling windows are computed per station on that
  station's own hourly grid, so station histories are never mixed.
* The hourly grid is a *structural* reindex: missing hours become NaN, they are never filled.
  lag-k therefore always means "k hours earlier", never "k rows earlier".
* Every feature for origin t uses observations at or before t. Targets are pm(t+h).
* Negative PM2.5 would be treated as invalid (set to missing, never zero). Zeros and very high readings are kept.
* Weather columns that are entirely empty are excluded (not fabricated, not imputed).
* Output is a wide float32 table (one row per station-origin, six target columns) - 6x smaller than a
  long (origin x lead) table.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

LEADS: tuple[int, ...] = (1, 2, 3, 4, 5, 6)
MAX_LEAD = max(LEADS)
PM_LAGS: tuple[int, ...] = (1, 2, 3, 6, 12, 24, 48, 168)
WEATHER_COLS = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m", "pressure_msl"]
LOCAL_TZ = "Asia/Kolkata"
# Hour index = whole hours since 1970-01-01T05:30Z (== 1970-01-01T00:00+05:30). The source stamps are exact
# IST hours, so this index is integer-exact and converts back to the original IST wall-clock hour.
_EPOCH = pd.Timestamp("1970-01-01T05:30:00", tz="UTC")


def hour_index_to_ts(h) -> pd.Timestamp:
    return (_EPOCH + pd.Timedelta(hours=int(h))).tz_convert(LOCAL_TZ)

# Order matters: this is the feature schema stored with the model.
NUMERIC_FEATURES: list[str] = (
    ["pm25_t0"]
    + [f"pm25_lag{k}" for k in PM_LAGS]
    + ["roll_mean_6", "roll_mean_24", "roll_std_6", "roll_std_24", "roll_max_24", "diff_1", "diff_3", "n_valid_24h"]
    + ["hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos"]
)
STATION_FEATURE = "station_code"
FEATURE_NAMES: list[str] = NUMERIC_FEATURES + [STATION_FEATURE]

# hours (relative to the forecast origin) at which each feature was observed; all must be <= 0
FEATURE_AVAILABILITY_OFFSET_H: dict[str, int] = {
    "pm25_t0": 0,
    **{f"pm25_lag{k}": -k for k in PM_LAGS},
    "roll_mean_6": 0, "roll_mean_24": 0, "roll_std_6": 0, "roll_std_24": 0, "roll_max_24": 0,
    "diff_1": 0, "diff_3": 0, "n_valid_24h": 0,
    "hour_sin": 0, "hour_cos": 0, "dow_sin": 0, "dow_cos": 0, "month_sin": 0, "month_cos": 0,
    STATION_FEATURE: 0,
}

CSV_COLUMNS = ["station_id", "station_name", "latitude", "longitude", "valid_time", "pm2_5_ug_m3", *WEATHER_COLS]
CSV_DTYPES = {
    "station_id": "category", "station_name": "category",
    "latitude": "float32", "longitude": "float32", "pm2_5_ug_m3": "float32",
    **{c: "float32" for c in WEATHER_COLS},
}


@dataclass
class FeatureTable:
    """Wide supervised table. All arrays share the same first dimension (rows = station x origin hour)."""
    X: np.ndarray                 # float32 [n, len(FEATURE_NAMES)]
    Y: np.ndarray                 # float32 [n, 6] target pm(t+h)
    S: np.ndarray                 # float32 [n, 6] seasonal-persistence baseline pm(t+h-24)
    th: np.ndarray                # int64 origin time, hours since Unix epoch (UTC)
    station_code: np.ndarray      # int16
    station_names: list[str]      # code -> station_id
    feature_names: list[str] = field(default_factory=lambda: list(FEATURE_NAMES))

    @property
    def n(self) -> int:
        return int(self.X.shape[0])

    def col(self, name: str) -> np.ndarray:
        return self.X[:, self.feature_names.index(name)]


# ----------------------------------------------------------------------------- loading / audit
def load_cpcb_csv(path: str | Path) -> pd.DataFrame:
    """Efficient CSV read: only needed columns, compact dtypes, tz-aware UTC timestamps."""
    path = Path(path)
    header = pd.read_csv(path, nrows=0).columns.tolist()
    missing = [c for c in ("station_id", "valid_time", "pm2_5_ug_m3") if c not in header]
    if missing:
        raise ValueError(f"CPCB CSV is missing required columns: {missing}")
    use = [c for c in CSV_COLUMNS if c in header]
    df = pd.read_csv(path, usecols=use, dtype={k: v for k, v in CSV_DTYPES.items() if k in use})
    ts = pd.to_datetime(df["valid_time"], utc=True, errors="coerce")
    if ts.isna().any():
        raise ValueError(f"valid_time has {int(ts.isna().sum())} unparseable timestamps")
    df["valid_time"] = ts
    df["station_id"] = df["station_id"].astype(str).astype("category")
    return df


def dataset_fingerprint(path: str | Path) -> dict:
    """Cheap, stable fingerprint: size + sha256 of head/tail 1 MiB + row count is added by the caller."""
    p = Path(path)
    size = p.stat().st_size
    h = hashlib.sha256()
    with p.open("rb") as f:
        h.update(f.read(1 << 20))
        f.seek(max(0, size - (1 << 20)))
        h.update(f.read(1 << 20))
    h.update(str(size).encode())
    return {"file": p.name, "size_bytes": size, "sha256_head_tail_size": h.hexdigest()}


def audit_dataframe(df: pd.DataFrame, extreme_threshold: float = 500.0) -> dict:
    """Actual data audit. Nothing is modified; every exclusion is counted and explained."""
    pm = df["pm2_5_ug_m3"].astype("float64")
    ts = df["valid_time"]
    per_station = []
    for sid, g in df.groupby("station_id", observed=True):
        t = g["valid_time"]
        grid = int((t.max() - t.min()) / pd.Timedelta(hours=1)) + 1
        uniq = int(t.nunique())
        per_station.append({
            "station_id": str(sid), "rows": int(len(g)), "first": str(t.min().tz_convert(LOCAL_TZ)), "last": str(t.max().tz_convert(LOCAL_TZ)),
            "hourly_grid_slots": grid, "missing_hours": grid - uniq, "coverage": round(uniq / grid, 4),
            "n_lat": int(g["latitude"].nunique()) if "latitude" in g else None,
            "n_lon": int(g["longitude"].nunique()) if "longitude" in g else None,
        })
    weather = {c: int(df[c].notna().sum()) if c in df else 0 for c in WEATHER_COLS}
    on_hour = bool(((ts.dt.minute == 30) | (ts.dt.minute == 0)).all())
    audit = {
        "rows": int(len(df)),
        "stations": int(df["station_id"].nunique()),
        "timestamp_min_local": str(ts.min().tz_convert(LOCAL_TZ)),
        "timestamp_max_local": str(ts.max().tz_convert(LOCAL_TZ)),
        "timezone": "source timestamps carry +05:30 (Asia/Kolkata); stored internally as UTC",
        "all_timestamps_hour_aligned_ist": bool(((ts.dt.tz_convert(LOCAL_TZ).dt.minute == 0) & (ts.dt.tz_convert(LOCAL_TZ).dt.second == 0)).all()),
        "duplicate_station_time_rows": int(df.duplicated(["station_id", "valid_time"]).sum()),
        "missing_pm25_rows": int(pm.isna().sum()),
        "negative_pm25_rows": int((pm < 0).sum()),
        "zero_pm25_rows": int((pm == 0).sum()),
        "pm25_min": float(pm.min()), "pm25_max": float(pm.max()),
        "pm25_quantiles": {str(q): round(float(pm.quantile(q)), 2) for q in (0.01, 0.25, 0.5, 0.75, 0.95, 0.99, 0.999)},
        "rows_ge_extreme_threshold": {"threshold_ug_m3": extreme_threshold, "n": int((pm >= extreme_threshold).sum())},
        "rows_equal_to_sensor_cap_1000": int((pm >= 1000).sum()),
        "station_coordinate_inconsistent": [s["station_id"] for s in per_station if (s["n_lat"] or 1) > 1 or (s["n_lon"] or 1) > 1],
        "station_name_to_id_one_to_one": bool(df.groupby("station_id", observed=True)["station_name"].nunique().max() == 1) if "station_name" in df else None,
        "weather_non_null_counts": weather,
        "weather_features_available": any(v > 0 for v in weather.values()),
        "total_missing_hourly_slots_within_station_ranges": int(sum(s["missing_hours"] for s in per_station)),
        "per_station": per_station,
        "policy": [
            "Original CSV is never modified.",
            "Negative PM2.5 (none found) would be set to missing, not zero.",
            "No high reading is removed as an outlier; values up to the source maximum are kept (high values are real pollution episodes or sensor caps and are documented, not hidden).",
            "Missing hourly slots are left missing (structural NaN on the grid); no timestamps or values are manufactured.",
            "Station histories are kept separate; lags never cross stations.",
            "Weather columns are entirely empty in this CPCB pollutant extract and are excluded from the feature set.",
        ],
    }
    return audit


# ----------------------------------------------------------------------------- features
def _station_block(pm: np.ndarray, hours: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Features/targets for one station on a contiguous hourly grid. `pm` has NaN for missing hours."""
    n = len(pm)
    s = pd.Series(pm)
    cols: dict[str, np.ndarray] = {"pm25_t0": pm}
    for k in PM_LAGS:
        cols[f"pm25_lag{k}"] = s.shift(k).to_numpy()
    r6, r24 = s.rolling(6, min_periods=3), s.rolling(24, min_periods=12)
    cols["roll_mean_6"] = r6.mean().to_numpy()
    cols["roll_mean_24"] = r24.mean().to_numpy()
    cols["roll_std_6"] = r6.std().to_numpy()
    cols["roll_std_24"] = r24.std().to_numpy()
    cols["roll_max_24"] = r24.max().to_numpy()
    cols["diff_1"] = pm - cols["pm25_lag1"]
    cols["diff_3"] = pm - cols["pm25_lag3"]
    cols["n_valid_24h"] = s.notna().astype("float32").rolling(24, min_periods=1).sum().to_numpy()
    local = (_EPOCH + pd.to_timedelta(hours, unit="h")).tz_convert(LOCAL_TZ)
    cols["hour_sin"] = np.sin(2 * np.pi * local.hour / 24)
    cols["hour_cos"] = np.cos(2 * np.pi * local.hour / 24)
    cols["dow_sin"] = np.sin(2 * np.pi * local.dayofweek / 7)
    cols["dow_cos"] = np.cos(2 * np.pi * local.dayofweek / 7)
    cols["month_sin"] = np.sin(2 * np.pi * (local.month - 1) / 12)
    cols["month_cos"] = np.cos(2 * np.pi * (local.month - 1) / 12)
    X = np.empty((n, len(NUMERIC_FEATURES)), dtype=np.float32)
    for j, name in enumerate(NUMERIC_FEATURES):
        X[:, j] = cols[name]
    Y = np.full((n, len(LEADS)), np.nan, dtype=np.float32)
    S = np.full((n, len(LEADS)), np.nan, dtype=np.float32)
    for j, h in enumerate(LEADS):
        Y[: n - h, j] = pm[h:]           # target pm(t+h)
        S[:, j] = s.shift(24 - h).to_numpy()  # seasonal persistence: pm(t+h-24), observed at/before t because h <= 6 < 24
    return X, Y, S


def build_feature_table(df: pd.DataFrame, station_order: list[str] | None = None,
                        require_target: bool = True, only_last_origin: bool = False) -> tuple[FeatureTable, dict]:
    """Build the wide table from a station-time dataframe (columns: station_id, valid_time[UTC], pm2_5_ug_m3).

    require_target=True  -> keep only rows whose origin PM2.5 is observed (training/evaluation).
    only_last_origin=True -> keep only each station's final grid hour (inference).
    """
    stations = station_order or sorted(df["station_id"].astype(str).unique())
    code_of = {s: i for i, s in enumerate(stations)}
    Xs, Ys, Ss, Ts, Cs = [], [], [], [], []
    stats = {"hourly_grid_rows": 0, "negative_set_missing": 0, "duplicates_dropped": 0, "missing_on_grid": 0}
    for sid, g in df.groupby("station_id", observed=True, sort=True):
        sid = str(sid)
        if sid not in code_of:
            raise ValueError(f"station {sid!r} not in the model's station encoding")
        g = g.sort_values("valid_time")
        dup = g["valid_time"].duplicated(keep="last")
        stats["duplicates_dropped"] += int(dup.sum())
        g = g.loc[~dup]
        h = ((g["valid_time"] - _EPOCH) // pd.Timedelta(hours=1)).to_numpy(dtype="int64")
        pm_obs = g["pm2_5_ug_m3"].to_numpy(dtype="float32")
        neg = pm_obs < 0
        stats["negative_set_missing"] += int(neg.sum())
        pm_obs = np.where(neg, np.nan, pm_obs)  # invalid -> missing (never zero)
        lo, hi = int(h.min()), int(h.max())
        grid = np.arange(lo, hi + 1, dtype=np.int64)
        pm = np.full(len(grid), np.nan, dtype=np.float32)
        pm[(h - lo)] = pm_obs
        stats["hourly_grid_rows"] += len(grid)
        stats["missing_on_grid"] += int(np.isnan(pm).sum())
        X, Y, S = _station_block(pm, grid)
        keep = np.ones(len(grid), dtype=bool)
        if require_target:
            keep &= ~np.isnan(pm)
        if only_last_origin:
            keep = np.zeros(len(grid), dtype=bool)
            keep[-1] = True
        Xs.append(X[keep]); Ys.append(Y[keep]); Ss.append(S[keep]); Ts.append(grid[keep])
        Cs.append(np.full(int(keep.sum()), code_of[sid], dtype=np.int16))
    Xn = np.concatenate(Xs); Cn = np.concatenate(Cs)
    X = np.concatenate([Xn, Cn.astype(np.float32)[:, None]], axis=1)
    th = np.concatenate(Ts)
    order = np.argsort(th, kind="stable")  # global chronological order (ties keep station order)
    tab = FeatureTable(X=X[order], Y=np.concatenate(Ys)[order], S=np.concatenate(Ss)[order], th=th[order],
                       station_code=Cn[order], station_names=stations)
    return tab, stats


# ----------------------------------------------------------------------------- splits
@dataclass
class Split:
    val_start_h: int
    test_start_h: int
    gap_h: int = MAX_LEAD

    def masks(self, th: np.ndarray) -> dict[str, np.ndarray]:
        """Purged chronological masks by origin hour. A train/val row needs *all* horizons' target times
        to fall before the next block, i.e. origin + max_lead < next_block_start."""
        return {
            "train": th + self.gap_h < self.val_start_h,
            "val": (th >= self.val_start_h) & (th + self.gap_h < self.test_start_h),
            "test": th >= self.test_start_h,
        }

    def to_dict(self) -> dict:
        f = lambda h: str(hour_index_to_ts(h))  # noqa: E731
        return {"val_start": f(self.val_start_h), "test_start": f(self.test_start_h), "purge_gap_hours": self.gap_h,
                "rule": "train/val rows are used only if origin + 6h < start of the next block, so no label overlaps the next period"}


def make_split(th: np.ndarray, train_frac: float = 0.6, val_frac: float = 0.2) -> Split:
    if not (0 < train_frac < 1 and 0 < val_frac < 1 and train_frac + val_frac < 1):
        raise ValueError("fractions must satisfy 0 < train, val and train + val < 1")
    u = np.unique(th)
    if len(u) < 500:
        raise ValueError(f"need >= 500 distinct origin hours for a meaningful split, got {len(u)}")
    return Split(int(u[int(len(u) * train_frac)]), int(u[int(len(u) * (train_frac + val_frac))]))


def assert_no_leakage(tab: FeatureTable, split: Split) -> dict:
    """Structural leakage checks. Raises AssertionError on violation."""
    for name, off in FEATURE_AVAILABILITY_OFFSET_H.items():
        assert off <= 0, f"feature {name} uses the future ({off}h)"
    assert set(FEATURE_AVAILABILITY_OFFSET_H) == set(tab.feature_names), "feature availability map out of sync with schema"
    m = split.masks(tab.th)
    tr, va, te = (np.flatnonzero(m[k]) for k in ("train", "val", "test"))
    assert len(tr) and len(va) and len(te), "an evaluation block is empty"
    assert tab.th[tr].max() + MAX_LEAD < tab.th[va].min(), "train labels overlap validation"
    assert tab.th[va].max() + MAX_LEAD < tab.th[te].min(), "validation labels overlap test"
    assert not (m["train"] & m["val"]).any() and not (m["val"] & m["test"]).any() and not (m["train"] & m["test"]).any()
    return {"feature_timing_ok": True, "train_label_end_before_val_start": True, "val_label_end_before_test_start": True,
            "n_train_origins": int(len(tr)), "n_val_origins": int(len(va)), "n_test_origins": int(len(te))}
