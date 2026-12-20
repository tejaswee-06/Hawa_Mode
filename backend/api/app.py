"""FastAPI application — local HTTP API for Hawa Mode (no AWS required).

Run:   python -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
Docs:  http://127.0.0.1:8000/docs  (Swagger)   http://127.0.0.1:8000/redoc
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..config import NAMED_LOCATIONS, OSM_ATTRIBUTION, get_settings
from ..contracts.api_models import ErrorResponse, ForecastStatus, RouteCompareRequest, RouteCompareResponse
from .service import HawaService, ServiceError

_service: HawaService | None = None


def get_service() -> HawaService:
    global _service
    if _service is None:
        _service = HawaService()
    return _service


def set_service(service: HawaService | None) -> None:
    """Used by tests to inject a service with controlled settings/fixtures."""
    global _service
    _service = service


@asynccontextmanager
async def lifespan(app: FastAPI):
    svc = get_service()
    svc.load_graph()
    svc.start_background_ingestion()
    yield
    svc.stop()


def create_app(start_background: bool = True) -> FastAPI:
    app = FastAPI(
        title="Hawa Mode API",
        version="1.0.0",
        description=(
            "Pollution-aware route and departure planning for the Bandra West -> Goregaon West pilot corridor.\n\n"
            "Compares the **fastest** route with the route of **lowest estimated PM2.5 concentration-time exposure** "
            "(µg·h/m³) and scores the next six hourly departure windows.\n\n"
            "Estimates only: PM2.5 comes from the Open-Meteo/CAMS global model (~45 km) with declared road-class "
            "multipliers. Not a measurement, not a dose, not medical advice. Map data " + OSM_ATTRIBUTION
        ),
        lifespan=lifespan if start_background else None,
    )
    origins = list(get_settings().cors_origins) or ["*"]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "OPTIONS"],
                       allow_headers=["content-type", "authorization"])

    @app.exception_handler(ServiceError)
    async def _service_error(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status_code, content=exc.body())

    err = {400: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}

    @app.get("/", tags=["meta"])
    def root():
        svc = get_service()
        return {"name": "Hawa Mode API", "data_mode": svc.settings.data_mode, "docs": "/docs",
                "endpoints": ["POST /route/compare", "GET /forecast/status", "GET /benchmark", "POST /benchmark/run",
                              "POST /ingest/run", "GET /graph/status", "GET /locations", "GET /health"],
                "attribution": OSM_ATTRIBUTION}

    @app.get("/health", tags=["meta"])
    def health():
        svc = get_service()
        return {"status": "ok", "data_mode": svc.settings.data_mode, "graph_loaded": svc.graph is not None,
                "graph_error": svc.graph_error, "storage_backend": svc.settings.storage_backend}

    @app.get("/locations", tags=["meta"])
    def locations():
        return {"locations": [{"name": k.title(), "lat": v[0], "lon": v[1]} for k, v in NAMED_LOCATIONS.items()],
                "note": "Approximate locality points; any lat/lon inside the corridor graph is also accepted."}

    @app.post("/route/compare", response_model=RouteCompareResponse, responses=err, tags=["routing"])
    def route_compare(body: RouteCompareRequest):
        return get_service().compare(body.model_dump())

    @app.get("/forecast/status", response_model=ForecastStatus, tags=["data"])
    def forecast_status(corridor_id: Optional[str] = Query(None, description="Only BANDRA_GOREGAON is configured")):
        return get_service().forecast_status()

    @app.post("/ingest/run", tags=["data"])
    def ingest_run(force: bool = Query(False, description="Re-fetch even if this UTC hour was already collected")):
        return get_service().ingest(force=force)

    @app.get("/graph/status", tags=["data"])
    def graph_status():
        return get_service().graph_status()

    @app.get("/benchmark", responses={404: {"model": ErrorResponse}}, tags=["benchmark"])
    def benchmark(include_pairs: bool = Query(False, description="Include all per-pair rows")):
        svc = get_service()
        res = svc.cached_benchmark()
        if res is None:
            raise ServiceError(404, "No benchmark has been run yet for this data mode.",
                               how_to_fix="POST /benchmark/run (or python scripts/run_benchmark.py)")
        if not include_pairs:
            res = {k: v for k, v in res.items() if k != "pairs"}
        return res

    @app.post("/benchmark/run", responses=err, tags=["benchmark"])
    def benchmark_run(pairs: int = Query(100, ge=1, le=500), seed: int = Query(42),
                      departure_time: Optional[str] = Query(None)):
        res = get_service().run_benchmark(n_pairs=pairs, seed=seed, departure_time=departure_time)
        return {k: v for k, v in res.items() if k != "pairs"}

    return app


app = create_app()
