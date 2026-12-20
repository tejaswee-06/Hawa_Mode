"""Intelligence endpoints: CPCB-trained forecasting, grounded advisory and transparency.

Integrated from Shreya's workstream into the single Hawa Mode API. The route engine,
the departure engine (backend/departure/scoring.py) and the 100-OD benchmark
(backend/benchmark/od_benchmark.py) stay authoritative; these endpoints add:

- GET  /forecast/model          CPCB model status + live/stale decision + data-source strategy
- GET  /forecast/stations       CPCB stations known to the model, with observation freshness
- POST /forecast/predict        station forecast: ML -> persistence -> (explicit) historical replay
- GET  /forecast/evaluation     chronological backtest summary (historical, not live accuracy)
- GET  /advisory/status         is Amazon Bedrock configured? (never returns credentials)
- POST /advisory/generate       explain supplied facts (Bedrock if enabled, validated, else template)
- POST /advisory/fallback       deterministic template only
- GET  /transparency            sources, assumptions, limitations, methodology
"""
from __future__ import annotations

import csv
import json
from typing import Callable, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..config import PROJECT_ROOT
from .service import ServiceError

EVAL_DIR = PROJECT_ROOT / "reports" / "model_evaluation"

TRANSPARENCY = {
    "dataset_sources": [
        {"name": "Open-Meteo Air Quality API (CAMS global)", "url": "https://open-meteo.com/en/docs/air-quality-api",
         "use": "The only PM2.5 source attached to road edges (routing, departure windows).",
         "attribution": "Open-Meteo.com and Copernicus CAMS (CC BY 4.0)"},
        {"name": "Open-Meteo Weather API", "url": "https://open-meteo.com/en/docs", "use": "Weather context."},
        {"name": "OpenStreetMap", "url": "https://www.openstreetmap.org/copyright",
         "use": "Directed drive road graph (OSMnx network_type='drive').", "attribution": "© OpenStreetMap contributors, ODbL"},
        {"name": "XKDR India Air Quality Database / CPCB CAAQM", "url": "https://airquality.xkdr.org/",
         "use": "Historical Mumbai station PM2.5 for training and evaluating the station forecaster only.",
         "attribution": "XKDR Forum and CPCB CAAQM (CC BY 4.0)"},
    ],
    "assumptions": [
        "Global CAMS PM2.5 is ~0.4° (~45 km) and 3-hourly natively: it cannot separate individual Mumbai streets.",
        "Road-class multipliers (1.40/1.15/0.95/0.75) and speeds (30/24/20/16 km/h) are declared heuristics.",
        "Edge concentration = interpolated CAMS base x road multiplier; travel times are free-flow estimates.",
        "Exposure is a concentration-time index (µg·h/m³); inhaled mass is a simplified display estimate only.",
    ],
    "limitations": [
        "The CPCB extract ends on 2026-11-08 23:00 IST; it is historical and never shown as current air quality.",
        "Station forecasts describe one monitoring station, not road segments, and are not used for routing.",
        "CPCB weather columns are empty in the extract; no weather values were fabricated.",
        "Historical backtest metrics do not prove live forecast accuracy.",
    ],
    "methodology": {
        "routing": "Two independent A* searches (time; C x t) with admissible heuristics, verified against Dijkstra.",
        "departure": "Next six hourly departures; frozen-snapshot A* per candidate, time-dependent evaluation at edge entry times.",
        "forecast": "Chronological 60/20/20 split with label purge, rolling-origin folds, block bootstrap, promotion gates vs persistence.",
        "benchmark": "100 seeded OD pairs on the actual route engine, identical graph/snapshot/speeds, A* vs Dijkstra check.",
        "advisory": "LLM explains computed facts only; validator rejects ungrounded numbers/claims; deterministic fallback.",
    },
}


class StationForecastRequest(BaseModel):
    station_id: str = Field(min_length=1, max_length=64)
    allow_stale_history: bool = Field(False, description="Return a clearly labelled historical replay when the "
                                                         "latest observation is older than 6 h.")
    history: Optional[list[dict]] = Field(None, description="Optional recent observations: station_id, valid_time, "
                                                            "pm2_5_ug_m3 (at least 24 valid rows; 168 recommended).")


class AdvisoryRequest(BaseModel):
    facts: dict
    language: Literal["en", "hinglish"] = "en"
    use_bedrock: bool = True


def _read_csv(path):
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _ml_available() -> None:
    """The lean AWS Lambda bundle ships without pandas/scikit-learn; say so instead of failing with 500."""
    try:
        import joblib  # noqa: F401
        import pandas  # noqa: F401
        import sklearn  # noqa: F401
    except ImportError as exc:
        raise ServiceError(503, "The CPCB forecasting layer is not included in this deployment.",
                           how_to_fix="It runs in the full local server (START_HAWA_MODE.bat). Route exposure never "
                                      "depends on it.", detail=str(exc)) from exc


def build_router(get_service: Callable) -> APIRouter:
    router = APIRouter()

    @router.get("/forecast/model", tags=["forecast-ml"])
    def forecast_model():
        _ml_available()
        from ..intelligence.strategy import data_source_strategy, ml_decision
        svc = get_service()
        ml = ml_decision()
        env_ok = svc.forecast_status().get("status") == "ok"
        return {**ml, "data_source_strategy": data_source_strategy({"has_data": env_ok}, ml)}

    @router.get("/forecast/stations", tags=["forecast-ml"])
    def forecast_stations():
        _ml_available()
        from ..intelligence.strategy import station_catalog
        rows = station_catalog()
        if not rows:
            raise ServiceError(503, "No CPCB station history is installed.",
                               how_to_fix="Restore backend/data/cpcb/runtime/station_history_tail.csv.gz")
        return {"stations": rows, "count": len(rows),
                "note": "Observation times come from the bundled historical CPCB extract; stale stations are not live."}

    @router.post("/forecast/predict", tags=["forecast-ml"])
    def forecast_predict(body: StationForecastRequest):
        _ml_available()
        from ..intelligence.strategy import station_forecast
        try:
            out = station_forecast(body.station_id, body.history, body.allow_stale_history)
        except FileNotFoundError as exc:
            raise ServiceError(503, str(exc)) from exc
        except ValueError as exc:
            raise ServiceError(422, str(exc)) from exc
        if out["status"] == "unavailable_stale":
            raise ServiceError(409, "Station history is stale; no live forecast is made.",
                               how_to_fix="Send recent station history, or set allow_stale_history=true for a labelled "
                                          "historical replay.", detail=out)
        return out

    @router.get("/forecast/evaluation", tags=["forecast-ml"])
    def forecast_evaluation():
        by_h = _read_csv(EVAL_DIR / "cpcb_metrics_by_horizon.csv")
        gates_path = EVAL_DIR / "cpcb_promotion_gates.json"
        gates = json.loads(gates_path.read_text(encoding="utf-8")) if gates_path.is_file() else None
        if not by_h:
            raise ServiceError(404, "No CPCB model evaluation report is installed.",
                               how_to_fix="python scripts/train_cpcb_models.py (after scripts/build_cpcb_dataset.py)")
        return {"metrics_by_horizon": by_h, "promotion_gates": gates,
                "report": "reports/model_evaluation/cpcb_model_evaluation_report.md",
                "note": ("Chronological backtest on historical CPCB station data. It is evidence of past performance "
                         "against persistence, not proof of live accuracy and not roadside exposure validation.")}

    @router.get("/advisory/status", tags=["advisory"])
    def advisory_status():
        s = get_service().settings
        return {"bedrock_enabled": s.bedrock_enabled, "model_configured": bool(s.bedrock_model_id),
                "ready": s.bedrock_ready, "region": s.region,
                "fallback": "deterministic template (always available)"}

    @router.post("/advisory/generate", tags=["advisory"])
    def advisory_generate(body: AdvisoryRequest):
        from ..intelligence.advisory_bridge import make_advisor
        from ..intelligence.genai.facts import AdvisoryFacts
        from ..intelligence.genai.service import generate_advisory
        try:
            facts = AdvisoryFacts(**body.facts)
        except ValueError as exc:
            raise ServiceError(422, f"Facts are invalid or inconsistent: {exc}") from exc
        advisor = make_advisor(get_service().settings) if body.use_bedrock else None
        return generate_advisory(facts, body.language, advisor)

    @router.post("/advisory/fallback", tags=["advisory"])
    def advisory_fallback(body: AdvisoryRequest):
        from ..intelligence.genai.facts import AdvisoryFacts
        from ..intelligence.genai.service import deterministic_result
        try:
            facts = AdvisoryFacts(**body.facts)
        except ValueError as exc:
            raise ServiceError(422, f"Facts are invalid or inconsistent: {exc}") from exc
        return deterministic_result(facts, body.language, "requested_fallback")

    @router.get("/transparency", tags=["meta"])
    def transparency():
        return TRANSPARENCY

    return router
