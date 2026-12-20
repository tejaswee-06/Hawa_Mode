"""PM2.5 short-horizon forecasting experiment (masterplan section 11) — regression, not classification.

Models: persistence baseline (mandatory benchmark), Ridge, Random Forest, Gradient Boosting.
Features (all known at forecast origin t; nothing from after t):
  lagged PM2.5 (t, t-1, t-2, t-3, t-6), 6-h trailing mean, temperature, relative humidity,
  wind speed, wind direction (sin/cos), pressure, hour of day (sin/cos), day of week, horizon.
Target: PM2.5 at t + h for h in {1, 3, 6} hours (one model family per horizon).

Evaluation protocol:
  * strict chronological train / validation / test split (70 / 15 / 15), with an
    h-row purge at each boundary so no target window crosses into the next block;
  * rolling-origin (expanding window) validation inside train+validation;
  * NO random shuffling, NO synthetic-data accuracy claims;
  * a model is "promoted" only if it beats persistence by >= PROMOTION_MARGIN on
    BOTH rolling-origin validation and the untouched test block. Otherwise the
    provider forecast / persistence stays in use. The application never depends
    on a model.

Data caveat: Open-Meteo history (past_days <= 92) is the CAMS model's own series,
not independent ground-truth measurements. Results describe how well the CAMS
series can be predicted from its own past + weather, not real-world accuracy.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np

HORIZONS = (1, 3, 6)
MIN_ROWS = 24 * 21          # >= 3 weeks of usable hourly rows per horizon
PROMOTION_MARGIN = 0.05     # must beat persistence MAE by >= 5 %
FEATURES = ["pm_lag0", "pm_lag1", "pm_lag2", "pm_lag3", "pm_lag6", "pm_mean6", "temperature_2m",
            "relative_humidity_2m", "wind_speed_10m", "wind_dir_sin", "wind_dir_cos", "pressure_msl",
            "hour_sin", "hour_cos", "day_of_week", "horizon_h"]


# ------------------------------------------------------------------ data loading
def records_from_store(store) -> list[dict]:
    """All curated canonical records ever written (local data/curated/** or S3 curated/)."""
    rows: list[dict] = []
    for key in store.list_keys("curated/"):
        if key.endswith(".jsonl"):
            rows += store.get_jsonl(key)
    return rows


def build_hourly_frame(records: list[dict]):
    """One hourly series per DISTINCT model cell (anchors in the same ~45 km cell are duplicates).

    Keeps the latest retrieval for each (anchor, hour) and only `valid` PM2.5 values.
    Returns (pandas.DataFrame indexed by UTC hour, info dict).
    """
    import pandas as pd
    best: dict[tuple[str, str], dict] = {}
    for r in records:
        if r.get("quality_flag") not in ("valid", "stale") or r.get("pm2_5_ug_m3") is None:
            continue
        if "SYNTHETIC" in str(r.get("source", "")).upper():
            continue  # never train/evaluate on synthetic fixtures in the real experiment
        k = (r["anchor_id"], r["valid_time_utc"])
        if k not in best or r["retrieved_at"] > best[k]["retrieved_at"]:
            best[k] = r
    if not best:
        return None, {"anchors": 0, "cells": 0, "rows": 0}
    cell_of: dict[str, tuple] = {}
    for (a, _), r in best.items():
        cell_of.setdefault(a, (r.get("resolved_latitude"), r.get("resolved_longitude")))
    # choose one anchor per distinct cell (first in sorted order)
    chosen: dict[tuple, str] = {}
    for a in sorted(cell_of):
        chosen.setdefault(cell_of[a], a)
    anchor = sorted(chosen.values())[len(chosen) // 2]  # middle cell/anchor of the corridor
    data = []
    for (a, vt), r in best.items():
        if a != anchor:
            continue
        w = r.get("weather", {})
        data.append({
            "time": pd.Timestamp(vt),
            "pm": float(r["pm2_5_ug_m3"]),
            **{k: (w.get(k, {}) or {}).get("value") for k in
               ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m", "pressure_msl")},
        })
    df = pd.DataFrame(data).set_index("time").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    full = pd.date_range(df.index.min(), df.index.max(), freq="h", tz="UTC")
    df = df.reindex(full)
    info = {"anchor_used": anchor, "anchors": len(cell_of), "distinct_model_cells": len(chosen),
            "hours_spanned": len(full), "hours_with_pm": int(df["pm"].notna().sum())}
    return df, info


def make_features(df, horizon: int):
    """Feature matrix for origin time t and target y(t+h). Uses only values at or before t."""
    import pandas as pd
    f = pd.DataFrame(index=df.index)
    pm = df["pm"]
    for lag in (0, 1, 2, 3, 6):
        f[f"pm_lag{lag}"] = pm.shift(lag)
    f["pm_mean6"] = pm.rolling(6, min_periods=6).mean()           # trailing window ends at t
    for k in ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "pressure_msl"):
        f[k] = pd.to_numeric(df[k], errors="coerce")
    wd = np.radians(pd.to_numeric(df["wind_direction_10m"], errors="coerce"))
    f["wind_dir_sin"], f["wind_dir_cos"] = np.sin(wd), np.cos(wd)
    local = df.index.tz_convert("Asia/Kolkata")
    f["hour_sin"] = np.sin(2 * np.pi * local.hour / 24)
    f["hour_cos"] = np.cos(2 * np.pi * local.hour / 24)
    f["day_of_week"] = local.dayofweek
    f["horizon_h"] = horizon
    y = pm.shift(-horizon).rename("target")
    out = f.join(y).dropna()
    return out[FEATURES], out["target"]


# ------------------------------------------------------------------ models
def _models():
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return {
        "ridge": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "random_forest": lambda: RandomForestRegressor(n_estimators=200, min_samples_leaf=5, random_state=0, n_jobs=-1),
        "gradient_boosting": lambda: GradientBoostingRegressor(n_estimators=300, learning_rate=0.05, max_depth=3,
                                                               random_state=0),
    }


def _metrics(y, p) -> dict:
    y, p = np.asarray(y, float), np.asarray(p, float)
    err = p - y
    mae = float(np.mean(np.abs(err)))
    rmse = float(math.sqrt(np.mean(err ** 2)))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = float(1 - np.sum(err ** 2) / ss_tot) if ss_tot > 0 else None
    return {"mae_ug_m3": mae, "rmse_ug_m3": rmse, "r2": r2, "n": int(y.size)}


def chronological_split(n: int, horizon: int, train: float = 0.70, val: float = 0.15) -> dict:
    """Index ranges with an h-row purge between blocks (no overlapping target windows)."""
    a = int(n * train)
    b = int(n * (train + val))
    return {"train": (0, max(0, a - horizon)), "val": (a, max(a, b - horizon)), "test": (b, n)}


def rolling_origin_folds(n: int, horizon: int, folds: int = 4, min_train: float = 0.5) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Expanding-window folds over [0, n): train [0, cut - h), validate [cut, cut + step)."""
    start = int(n * min_train)
    step = max(1, (n - start) // folds)
    out = []
    for i in range(folds):
        cut = start + i * step
        end = min(n, cut + step)
        if cut - horizon <= 10 or end <= cut:
            continue
        out.append(((0, cut - horizon), (cut, end)))
    return out


def evaluate_horizon(X, y, horizon: int) -> dict:
    n = len(y)
    times = X.index
    if n < MIN_ROWS:
        return {"horizon_h": horizon, "status": "insufficient_data", "usable_rows": n, "required_rows": MIN_ROWS}
    Xv, yv = X.to_numpy(float), y.to_numpy(float)
    sp = chronological_split(n, horizon)
    (tr0, tr1), (va0, va1), (te0, te1) = sp["train"], sp["val"], sp["test"]
    makers = _models()

    # rolling-origin validation over train+val block
    tv_end = va1
    ro: dict[str, list[float]] = {"persistence": [], **{m: [] for m in makers}}
    folds = rolling_origin_folds(tv_end, horizon)
    for (a0, a1), (b0, b1) in folds:
        ro["persistence"].append(_metrics(yv[b0:b1], Xv[b0:b1, 0])["mae_ug_m3"])
        for name, mk in makers.items():
            model = mk().fit(Xv[a0:a1], yv[a0:a1])
            ro[name].append(_metrics(yv[b0:b1], model.predict(Xv[b0:b1]))["mae_ug_m3"])
    ro_mean = {k: (float(np.mean(v)) if v else None) for k, v in ro.items()}

    # final fit on train+val (purged), evaluate once on untouched test
    fit_end = max(tr1, va1 - 0)
    test = {"persistence": _metrics(yv[te0:te1], Xv[te0:te1, 0])}
    for name, mk in makers.items():
        model = mk().fit(Xv[:fit_end], yv[:fit_end])
        test[name] = _metrics(yv[te0:te1], model.predict(Xv[te0:te1]))

    candidates = {k: v for k, v in ro_mean.items() if k != "persistence" and v is not None}
    best = min(candidates, key=candidates.get) if candidates else None
    p_ro, p_te = ro_mean["persistence"], test["persistence"]["mae_ug_m3"]
    promoted = bool(best and p_ro and candidates[best] <= p_ro * (1 - PROMOTION_MARGIN)
                    and test[best]["mae_ug_m3"] <= p_te * (1 - PROMOTION_MARGIN))
    fmt = lambda i: times[min(i, n - 1)].strftime("%Y-%m-%dT%H:%MZ")  # noqa: E731
    return {
        "horizon_h": horizon, "status": "evaluated", "usable_rows": n,
        "periods": {"train": [fmt(tr0), fmt(tr1 - 1)], "validation": [fmt(va0), fmt(va1 - 1)], "test": [fmt(te0), fmt(te1 - 1)]},
        "rolling_origin_folds": len(folds),
        "rolling_origin_mae_ug_m3": ro_mean,
        "test_metrics": test,
        "best_model_by_validation": best,
        "promoted": promoted,
        "decision": (f"{best} promoted: beats persistence by >= {PROMOTION_MARGIN:.0%} on rolling-origin and test MAE"
                     if promoted else "No model promoted: none beat persistence by the required margin on both "
                                      "rolling-origin validation and the held-out test block."),
    }


def run_evaluation(records: list[dict]) -> dict:
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    df, info = build_hourly_frame(records)
    base = {"created_at": created, "task": "PM2.5 regression, horizons 1/3/6 h", "features": FEATURES,
            "data_info": info, "promotion_margin": PROMOTION_MARGIN, "min_rows_per_horizon": MIN_ROWS,
            "limitations": [
                "Target series is Open-Meteo/CAMS model output (past_days archive), not independent roadside measurements.",
                "CAMS global is ~45 km / 3-hourly native; hourly values include provider interpolation.",
                "A single corridor cell is modelled; results do not generalise to other cities.",
                "Weather at the origin time is used; future weather (forecast) is deliberately not used to avoid leakage.",
            ]}
    if df is None or info.get("hours_with_pm", 0) == 0:
        return {**base, "status": "insufficient_data", "horizons": [],
                "what_is_needed": ("No real (non-synthetic) curated PM2.5 history found. Run "
                                   "`python scripts/run_ml_evaluation.py --fetch-history` (needs internet; fetches "
                                   "Open-Meteo past_days=92) or let hourly ingestion accumulate >= 3 weeks.")}
    horizons = []
    for h in HORIZONS:
        X, y = make_features(df, h)
        horizons.append(evaluate_horizon(X, y, h))
    statuses = {r["status"] for r in horizons}
    status = "evaluated" if statuses == {"evaluated"} else ("insufficient_data" if statuses == {"insufficient_data"} else "partial")
    out = {**base, "status": status, "horizons": horizons,
           "any_model_promoted": any(r.get("promoted") for r in horizons)}
    if status != "evaluated":
        out["what_is_needed"] = (f"At least {MIN_ROWS} consecutive usable hourly rows per horizon (~3 weeks). "
                                 "Fetch 92 days with `python scripts/run_ml_evaluation.py --fetch-history`.")
    return out
