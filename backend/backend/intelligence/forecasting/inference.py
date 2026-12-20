"""Inference for the trained real-CPCB Hawa Mode PM2.5 forecaster.

The inference path deliberately reuses the training feature builder so lags, timezone
handling, station encoding and rolling statistics cannot drift from training.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .cpcb_features import build_feature_table, LEADS

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_PATH = ROOT / "models" / "mumbai_cpcb_pm25_forecaster.joblib"
# Runtime inference reads a compact per-station tail of the CPCB history (enough for the 168 h lag).
# The full processed dataset (training only) is rebuilt from the raw extract by scripts/build_cpcb_dataset.py.
DEFAULT_DATA_PATH = ROOT / "data" / "cpcb" / "runtime" / "station_history_tail.csv.gz"
FULL_DATA_PATH = ROOT / "data" / "cpcb" / "processed" / "mumbai_cpcb_pm25_hourly.csv"
REQUIRED_HISTORY_COLUMNS = {"station_id", "valid_time", "pm2_5_ug_m3"}


class ModelUnavailableError(RuntimeError):
    pass


class InsufficientHistoryError(ValueError):
    pass


@lru_cache(maxsize=2)
def _load_bundle_cached(path_text: str, mtime_ns: int, size: int) -> dict[str, Any]:
    # mtime/size are cache-key components so a newly written model is picked up automatically.
    bundle = joblib.load(path_text)
    if not isinstance(bundle, dict) or "spec" not in bundle or "metadata" not in bundle:
        raise ModelUnavailableError("Model artifact has an unsupported format.")
    if list(bundle.get("leads", [])) != list(LEADS):
        raise ModelUnavailableError("Model artifact forecast horizons do not match the inference contract.")
    return bundle


def load_model_bundle(model_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(model_path or DEFAULT_MODEL_PATH)
    if not path.is_file():
        raise ModelUnavailableError(f"Trained CPCB model not found: {path}")
    stat = path.stat()
    return _load_bundle_cached(str(path.resolve()), stat.st_mtime_ns, stat.st_size)


def model_status(model_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(model_path or DEFAULT_MODEL_PATH)
    meta_path = path.with_suffix(".meta.json")
    if not path.is_file():
        return {
            "available": False,
            "promoted": False,
            "status": "unavailable",
            "model_version": None,
            "model_name": None,
            "forecast_horizons_hours": list(LEADS),
            "data_source": "XKDR India Air Quality Database / CPCB CAAQM",
            "message": "No trained CPCB model artifact is installed.",
        }
    try:
        bundle = load_model_bundle(path)
        meta = bundle["metadata"]
        last_origin = (meta.get("training_data_period_ist") or {}).get("last_origin")
        latest_age = None
        if last_origin:
            ts = pd.to_datetime(last_origin, utc=True, errors="coerce")
            if not pd.isna(ts):
                latest_age = max(0.0, float((pd.Timestamp.now(tz="UTC") - ts).total_seconds() / 3600.0))
        return {
            "available": True,
            "promoted": bool(meta.get("promoted", False)),
            "status": str(meta.get("status", "experimental")),
            "model_version": meta.get("model_version"),
            "model_name": meta.get("model_name"),
            "forecast_horizons_hours": list(meta.get("forecast_horizons_hours", LEADS)),
            "training_data_period_ist": meta.get("training_data_period_ist"),
            "latest_observation_age_hours": round(latest_age, 2) if latest_age is not None else None,
            "latest_observation_fresh": bool(latest_age is not None and latest_age <= 6.0),
            "data_source": "XKDR India Air Quality Database / CPCB CAAQM",
            "created_utc": meta.get("created_utc"),
            "promotion_note": meta.get("promotion_note"),
            "station_ids": list(bundle.get("station_to_code", {}).keys()),
            "metadata_path": str(meta_path.relative_to(ROOT)),
        }
    except Exception as exc:
        return {
            "available": False,
            "promoted": False,
            "status": "invalid_artifact",
            "model_version": None,
            "model_name": None,
            "forecast_horizons_hours": list(LEADS),
            "data_source": "XKDR India Air Quality Database / CPCB CAAQM",
            "message": f"Model artifact could not be loaded: {type(exc).__name__}: {exc}",
        }


def normalize_history(history: pd.DataFrame, station_id: str, known_stations: list[str]) -> pd.DataFrame:
    if not isinstance(history, pd.DataFrame):
        raise TypeError("history must be a pandas DataFrame")
    missing = REQUIRED_HISTORY_COLUMNS - set(history.columns)
    if missing:
        raise ValueError(f"history is missing required columns: {sorted(missing)}")
    sid = str(station_id)
    if sid not in set(known_stations):
        raise ValueError(f"Unknown station_id {sid!r}; station is not present in the trained model.")
    d = history.loc[:, ["station_id", "valid_time", "pm2_5_ug_m3"]].copy()
    d["station_id"] = d["station_id"].astype(str)
    d = d.loc[d["station_id"] == sid].copy()
    if d.empty:
        raise InsufficientHistoryError(f"No history supplied for station {sid!r}.")
    d["valid_time"] = pd.to_datetime(d["valid_time"], errors="coerce", utc=True, format="mixed")
    if d["valid_time"].isna().any():
        raise ValueError("history contains unparseable valid_time values.")
    d["pm2_5_ug_m3"] = pd.to_numeric(d["pm2_5_ug_m3"], errors="coerce")
    # Negative values are invalid measurements, never coerced to zero.
    d.loc[d["pm2_5_ug_m3"] < 0, "pm2_5_ug_m3"] = np.nan
    d = d.sort_values("valid_time").drop_duplicates(["station_id", "valid_time"], keep="last")
    valid = d["pm2_5_ug_m3"].notna()
    if not valid.any():
        raise InsufficientHistoryError("No valid non-negative PM2.5 observation is available.")
    # The origin is the latest valid measurement, not a later missing/invalid row.
    latest_valid_time = d.loc[valid, "valid_time"].max()
    d = d.loc[d["valid_time"] <= latest_valid_time].copy()
    d = d.sort_values("valid_time")
    if d["pm2_5_ug_m3"].notna().sum() < 24:
        raise InsufficientHistoryError("At least 24 valid observations are required; 168 hourly observations are recommended.")
    return d


def predict_from_history(history: pd.DataFrame, station_id: str, model_path: str | Path | None = None) -> dict[str, Any]:
    bundle = load_model_bundle(model_path)
    meta = bundle["metadata"]
    station_to_code = bundle["station_to_code"]
    station_order = [k for k, _ in sorted(station_to_code.items(), key=lambda kv: kv[1])]
    d = normalize_history(history, station_id, station_order)
    # Training and inference share the exact same feature builder and schema.
    table, stats = build_feature_table(
        d,
        station_order=station_order,
        require_target=False,
        only_last_origin=True,
    )
    if table.n != 1:
        raise RuntimeError(f"Expected one final station-origin row, got {table.n}.")
    if list(table.feature_names) != list(bundle.get("feature_names", [])):
        raise ModelUnavailableError("Inference feature schema does not match the saved model.")
    from . import cpcb_models as M
    pred = M.predict_spec(bundle["spec"], table.X)[0]
    origin = pd.to_datetime(d["valid_time"].max(), utc=True)
    local_origin = origin.tz_convert("Asia/Kolkata")
    now_utc = pd.Timestamp.now(tz="UTC")
    age_hours = float((now_utc - origin).total_seconds() / 3600.0)
    if age_hours < -1.0:
        raise ValueError("The latest supplied observation is more than one hour in the future.")
    outputs = []
    for h, value in zip(LEADS, pred):
        future = local_origin + pd.Timedelta(hours=int(h))
        outputs.append({
            "horizon_hours": int(h),
            "valid_time": future.isoformat(),
            "pm2_5_ug_m3": round(max(0.0, float(value)), 3),
        })
    return {
        "station_id": str(station_id),
        "origin_time": local_origin.isoformat(),
        "current_pm2_5_ug_m3": round(float(table.X[0, 0]), 3),
        "forecasts": outputs,
        "model": {
            "model_version": meta.get("model_version"),
            "model_name": meta.get("model_name"),
            "status": meta.get("status", "experimental"),
            "promoted": bool(meta.get("promoted", False)),
        },
        "data_quality": {
            "history_rows_used": int(len(d)),
            "valid_observations": int(d["pm2_5_ug_m3"].notna().sum()),
            "missing_hours_on_station_grid": int(stats.get("missing_on_grid", 0)),
            "weather_features_used": [],
            "source": "XKDR India Air Quality Database / CPCB CAAQM",
            "origin_age_hours": round(max(0.0, age_hours), 2),
            "freshness_status": "fresh" if -1.0 <= age_hours <= 6.0 else "stale",
            "is_fresh": bool(-1.0 <= age_hours <= 6.0),
        },
        "limitations": [
            "Forecasts are station-level estimates, not direct measurements of every road segment.",
            "Weather features were unavailable in the supplied CPCB pollutant extract and were not fabricated.",
            "Historical model performance does not guarantee future prediction accuracy.",
        ],
    }


def load_station_history(station_id: str, data_path: str | Path | None = None, rows_limit: int = 10000) -> pd.DataFrame:
    """Load cached local CPCB history for one station, avoiding repeated whole-file reads."""
    return _load_station_history_cached(str(Path(data_path or DEFAULT_DATA_PATH).resolve()), str(station_id), int(rows_limit)).copy()


@lru_cache(maxsize=32)
def _load_station_history_cached(path_text: str, station_id: str, rows_limit: int) -> pd.DataFrame:
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(f"Local CPCB dataset not found: {path}")
    # Chunked read avoids retaining the full million-row, 286 MB source CSV in the API process.
    parts = []
    cols = ["station_id", "valid_time", "pm2_5_ug_m3"]
    for chunk in pd.read_csv(path, usecols=cols, dtype={"station_id": "string", "pm2_5_ug_m3": "float32"}, chunksize=200_000):
        chunk = chunk.loc[chunk["station_id"].astype(str) == station_id]
        if not chunk.empty:
            parts.append(chunk)
    if not parts:
        raise ValueError(f"Station {station_id!r} was not found in the local CPCB dataset.")
    out = pd.concat(parts, ignore_index=True)
    out["valid_time"] = pd.to_datetime(out["valid_time"], errors="coerce", utc=True)
    out = out.dropna(subset=["valid_time"]).sort_values("valid_time").drop_duplicates(["station_id", "valid_time"], keep="last")
    # Retain enough chronological rows for the 168-hour lag plus a generous gap buffer.
    return out.tail(max(rows_limit, 1000)).reset_index(drop=True)
