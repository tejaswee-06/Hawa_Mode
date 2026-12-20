"""One data-source strategy for the whole Hawa Mode backend.

The four sources are NOT interchangeable, and this module is the only place that decides
which one answers which question:

| Question                                   | Source used                                   | Fallback                         |
|--------------------------------------------|-----------------------------------------------|----------------------------------|
| PM2.5 on road edges for routing/departure  | Open-Meteo CAMS forecast (snapshot store)     | none: Green route "unavailable"; |
|                                            |                                               | fastest route still computed     |
| Station-level PM2.5 for the next 1-6 hours | CPCB-trained HistGradientBoosting model, only | persistence baseline (latest     |
|                                            | if promoted AND station history <= 6 h old    | fresh observation carried)       |
| Model training and evaluation              | Historical CPCB CAAQM observations (XKDR)     | -                                |
| Plain-language explanation                 | Amazon Bedrock (if enabled), validated         | deterministic template           |

Historical CPCB rows are never presented as current measurements, and a station-level
forecast is never written onto road edges: CPCB stations and the CAMS grid are different
spatial supports, and no validated mapping between them exists in this project.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

FRESH_HOURS = 6.0
LEADS = (1, 2, 3, 4, 5, 6)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- station catalogue
@lru_cache(maxsize=4)
def _catalog_cached(path_text: str, mtime_ns: int) -> tuple[dict, ...]:
    import pandas as pd

    df = pd.read_csv(path_text, usecols=["station_id", "station_name", "latitude", "longitude", "valid_time", "pm2_5_ug_m3"],
                     dtype={"station_id": "string"})
    df["valid_time"] = pd.to_datetime(df["valid_time"], utc=True, errors="coerce", format="mixed")
    df = df.dropna(subset=["valid_time"])
    out = []
    for sid, g in df.groupby("station_id", sort=True):
        valid = g.dropna(subset=["pm2_5_ug_m3"])
        last = valid["valid_time"].max() if not valid.empty else None
        last_val = float(valid.loc[valid["valid_time"].idxmax(), "pm2_5_ug_m3"]) if not valid.empty else None
        out.append({
            "station_id": str(sid),
            "station_name": str(g["station_name"].iloc[-1]),
            "latitude": float(g["latitude"].iloc[-1]),
            "longitude": float(g["longitude"].iloc[-1]),
            "last_observation_utc": last.strftime("%Y-%m-%dT%H:%M:%SZ") if last is not None else None,
            "last_observation_pm2_5_ug_m3": round(last_val, 2) if last_val is not None and math.isfinite(last_val) else None,
            "rows_in_runtime_history": int(len(g)),
        })
    return tuple(out)


def station_catalog(data_path: Path | None = None, now: datetime | None = None) -> list[dict]:
    from .forecasting.inference import DEFAULT_DATA_PATH

    path = Path(data_path or DEFAULT_DATA_PATH)
    if not path.is_file():
        return []
    now = now or _utcnow()
    rows = []
    for r in _catalog_cached(str(path.resolve()), path.stat().st_mtime_ns):
        r = dict(r)
        age = None
        if r["last_observation_utc"]:
            t = datetime.strptime(r["last_observation_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            age = (now - t).total_seconds() / 3600.0
        r["observation_age_hours"] = round(age, 1) if age is not None else None
        r["is_fresh"] = bool(age is not None and -1.0 <= age <= FRESH_HOURS)
        r["freshness_status"] = "fresh" if r["is_fresh"] else "stale_historical"
        r["source"] = "XKDR India Air Quality Database / CPCB CAAQM (CC BY 4.0)"
        rows.append(r)
    return rows


# --------------------------------------------------------------------------- ML decision
def ml_decision(now: datetime | None = None) -> dict[str, Any]:
    """Is the CPCB-trained model allowed to produce a live station forecast right now?"""
    from .forecasting.inference import model_status

    now = now or _utcnow()
    st = model_status()
    stations = station_catalog(now=now)
    fresh = [s for s in stations if s["is_fresh"]]
    newest = max((s["last_observation_utc"] for s in stations if s["last_observation_utc"]), default=None)
    newest_age = None
    if newest:
        newest_age = (now - datetime.strptime(newest, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() / 3600
    reasons = []
    if not st.get("available"):
        reasons.append(st.get("message") or "No trained CPCB model artifact could be loaded.")
    elif not st.get("promoted"):
        reasons.append("The CPCB model did not pass every pre-registered promotion gate against persistence.")
    if not fresh:
        reasons.append(
            f"No CPCB station has an observation in the last {FRESH_HOURS:g} h "
            f"(newest local history ends {newest or 'never'}"
            + (f", {newest_age / 24:.0f} days ago" if newest_age is not None else "") + "). "
            "Historical rows are not current measurements, so no live ML forecast is made.")
    live_ok = bool(st.get("available") and st.get("promoted") and fresh)
    return {
        "model": {k: st.get(k) for k in ("available", "promoted", "status", "model_version", "model_name",
                                         "forecast_horizons_hours", "training_data_period_ist", "created_utc",
                                         "promotion_note", "data_source")},
        "stations_known": len(stations),
        "stations_with_fresh_history": len(fresh),
        "newest_station_observation_utc": newest,
        "newest_station_observation_age_hours": round(newest_age, 1) if newest_age is not None else None,
        "live_station_forecast_allowed": live_ok,
        "used_for_route_exposure": False,
        "decision": ("ml_station_forecast" if live_ok else
                     "persistence_baseline" if fresh else "unavailable_stale_inputs"),
        "reasons": reasons or ["Model promoted and at least one station has fresh history."],
        "historical_evaluation_note": ("Backtest MAE/RMSE come from a chronological evaluation on historical CPCB data "
                                       "(2020-2026). They describe past performance at monitoring stations, not live "
                                       "forecast accuracy and not roadside exposure."),
    }


# --------------------------------------------------------------------------- station forecast arbiter
def _persistence(history, station_id: str) -> dict:
    import pandas as pd

    d = history.loc[history["station_id"].astype(str) == str(station_id)].copy()
    d["valid_time"] = pd.to_datetime(d["valid_time"], utc=True, errors="coerce", format="mixed")
    d = d.dropna(subset=["valid_time", "pm2_5_ug_m3"])
    d = d[d["pm2_5_ug_m3"] >= 0]
    if d.empty:
        raise ValueError("No valid non-negative PM2.5 observation is available for the persistence baseline.")
    last = d.loc[d["valid_time"].idxmax()]
    origin = last["valid_time"].tz_convert("Asia/Kolkata")
    value = round(float(last["pm2_5_ug_m3"]), 3)
    return {
        "origin_time": origin.isoformat(),
        "current_pm2_5_ug_m3": value,
        "forecasts": [{"horizon_hours": h, "valid_time": (origin + pd.Timedelta(hours=h)).isoformat(), "pm2_5_ug_m3": value}
                      for h in LEADS],
    }


def station_forecast(station_id: str, history=None, allow_stale_history: bool = False,
                     now: datetime | None = None) -> dict[str, Any]:
    """ML (promoted + fresh) -> persistence (fresh) -> explicit historical replay (only if asked) -> unavailable."""
    import pandas as pd

    from .forecasting.inference import (DEFAULT_DATA_PATH, InsufficientHistoryError, ModelUnavailableError,
                                        load_station_history, model_status, predict_from_history)

    now = now or _utcnow()
    st = model_status()
    if history is None:
        history = load_station_history(station_id, DEFAULT_DATA_PATH)
        history_source = "bundled CPCB history (data/cpcb/runtime) - historical, not live"
    else:
        history = pd.DataFrame(history)
        history_source = "history supplied in the request"
    pers = _persistence(history, station_id)
    origin = pd.Timestamp(pers["origin_time"]).tz_convert("UTC").to_pydatetime()
    age_h = (now - origin).total_seconds() / 3600.0
    fresh = -1.0 <= age_h <= FRESH_HOURS
    base = {"station_id": str(station_id), "history_source": history_source,
            "origin_time": pers["origin_time"], "origin_age_hours": round(max(age_h, 0.0), 2),
            "is_fresh": fresh, "unit": "µg/m³", "persistence_baseline": pers["forecasts"],
            "limitations": [
                "Station-level estimate at one CPCB monitoring station; not a measurement of any road segment.",
                "Route exposure always uses the Open-Meteo CAMS forecast; this station forecast is context only.",
                "Historical backtest accuracy does not guarantee live accuracy.",
            ]}
    if not fresh and not allow_stale_history:
        return {**base, "status": "unavailable_stale", "method": None, "forecasts": [],
                "reason": (f"The latest observation is {age_h / 24:.1f} days old (limit {FRESH_HOURS:g} h). "
                           "Supply recent station history, or request an explicitly labelled historical replay.")}
    use_ml = bool(st.get("available") and st.get("promoted"))
    ml_result, ml_error = None, None
    if use_ml:
        try:
            ml_result = predict_from_history(history, station_id)
        except (InsufficientHistoryError, ModelUnavailableError, ValueError, TypeError, RuntimeError) as exc:
            ml_error = f"{type(exc).__name__}: {exc}"
    if ml_result:
        method = "ml_hist_gradient_boosting" if fresh else "historical_replay_ml"
        out = {**base, "status": "ok" if fresh else "historical_replay", "method": method,
               "forecasts": ml_result["forecasts"], "model": ml_result["model"],
               "data_quality": ml_result["data_quality"]}
    else:
        method = "persistence_baseline" if fresh else "historical_replay_persistence"
        out = {**base, "status": "ok" if fresh else "historical_replay", "method": method,
               "forecasts": pers["forecasts"],
               "fallback_reason": ml_error or ("model unavailable" if not st.get("available") else
                                               "model not promoted over persistence")}
    if not fresh:
        out["warning"] = ("HISTORICAL REPLAY: this forecast starts from an old observation and does not describe "
                          "current or future air quality.")
    return out


# --------------------------------------------------------------------------- strategy summary
def data_source_strategy(env_metadata: dict | None = None, ml: dict | None = None) -> dict[str, Any]:
    env_metadata = env_metadata or {}
    has_env = bool(env_metadata.get("has_data", env_metadata.get("valid_records")))
    return {
        "route_exposure_source": "open-meteo-cams" if has_env else "unavailable",
        "route_exposure_fallback": ("If no valid CAMS forecast covers the departure, the lowest-exposure route is "
                                    "reported as unavailable and only the fastest (travel-time) route is shown."),
        "station_forecast": (ml or {}).get("decision", "unknown"),
        "advisory": "Amazon Bedrock if enabled and validated, otherwise a deterministic template from the same facts.",
        "rules": [
            "CPCB CAAQM history is used for model training and evaluation only.",
            "Open-Meteo CAMS (~45 km, 3-hourly native) is the only source attached to road edges.",
            "The ML station forecast runs only when the model is promoted and station history is <= 6 h old.",
            "Persistence is the fallback station forecast; stale inputs give 'unavailable', never a guess.",
            "No source is silently substituted for another; every response names its source and timestamp.",
        ],
    }
