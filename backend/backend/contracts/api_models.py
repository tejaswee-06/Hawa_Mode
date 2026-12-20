"""Typed request/response models for the HTTP API (FastAPI / Swagger).

This is the contract consumed by Sohana's Next.js frontend. It supersedes
Tejaswee's `contracts/sohana_api_contract.md` (fields kept, units moved to µg·h/m³).
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Point(BaseModel):
    """Either a known corridor locality name or WGS84 coordinates."""
    name: Optional[str] = Field(None, examples=["Bandra West"])
    lat: Optional[float] = Field(None, ge=-90, le=90, examples=[19.0596])
    lon: Optional[float] = Field(None, ge=-180, le=180, examples=[72.8295])

    @model_validator(mode="after")
    def _need_name_or_coords(self):
        if self.name is None and (self.lat is None or self.lon is None):
            raise ValueError("Provide either 'name' or both 'lat' and 'lon'.")
        return self


class RouteCompareRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "origin": {"name": "Bandra West"},
        "destination": {"name": "Goregaon West"},
        "departure_time": "2026-12-20T09:00:00+05:30",
        "mode": "drive",
    }]})
    origin: Point
    destination: Point
    departure_time: Optional[str] = Field(
        None, description="ISO-8601. Naive times are read as Asia/Kolkata. Omit for 'now'.")
    mode: Literal["drive"] = "drive"
    include_departure_windows: bool = Field(True, description="Score the next six hourly departure candidates.")
    include_segments: bool = Field(False, description="Return per-edge PM2.5/time segments (larger payload).")
    include_advisory: bool = Field(True, description="Add a two-sentence grounded explanation (Bedrock if enabled, "
                                                     "otherwise the deterministic template).")
    language: Literal["en", "hinglish"] = Field("en", description="Language of the advisory text.")


class SearchStats(BaseModel):
    model_config = ConfigDict(extra="allow")
    heuristic: str
    explored_nodes: int
    queue_pops: int
    queue_pushes: int
    runtime_ms: float
    path_cost: float
    path_edges: int
    path_distance_m: float
    path_travel_time_s: float


class Geometry(BaseModel):
    type: Literal["LineString"]
    coordinates: list[list[float]]


class RouteResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    objective: str
    geometry: Geometry
    leaflet_positions: list[list[float]]
    distance_m: float
    distance_km: float
    duration_s: float
    duration_min: float
    exposure_index_ug_h_m3: Optional[float] = Field(None, description="Time-dependent concentration-time exposure index (µg·h/m³). Not a dose.")
    exposure_frozen_snapshot_ug_h_m3: Optional[float] = Field(None, description="Objective value at the departure-time snapshot.")
    mean_pm25_ug_m3: Optional[float]
    coverage_time_fraction: float
    coverage_length_fraction: float
    fallback_edges: int
    exposure_status: Literal["complete", "partial", "unavailable"]
    road_class_mix_m: dict[str, float]
    search: SearchStats
    node_ids: list[str]
    edge_ids: list[str]
    segments: Optional[list[dict[str, Any]]] = None


class Comparison(BaseModel):
    model_config = ConfigDict(extra="allow")
    verdict: Literal["same_route", "no_meaningful_difference", "lower_exposure_route_found",
                     "cleanest_unavailable", "cleanest_not_lower_when_time_dependent"]
    meaningful_difference: bool
    message: str
    tolerance_relative: float


class RouteCompareResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["ok", "partial"]
    data_mode: Literal["live", "fixture"]
    data_mode_warning: Optional[str]
    request: dict[str, Any]
    fastest_route: RouteResult
    cleanest_route: Optional[RouteResult]
    comparison: Comparison
    departure_windows: Optional[dict[str, Any]]
    data_coverage: dict[str, Any]
    source_metadata: dict[str, Any]
    quality_warnings: list[str]
    assumptions: list[str]
    engine: dict[str, Any]
    advisory: Optional[dict[str, Any]] = None
    forecast_source: Optional[dict[str, Any]] = None


class ForecastStatus(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["ok", "stale", "no_data"]
    data_mode: Literal["live", "fixture"]
    corridor_id: str
    latest_retrieved_at: Optional[str]
    data_age_hours: Optional[float]
    forecast_horizon: dict[str, Any]
    anchor_count: int
    anchors: list[dict[str, Any]]
    missing_records: int
    stale_records: int
    resolution: Optional[dict[str, Any]]
    flags: list[str]
    last_ingestion_runs: list[dict[str, Any]]
    storage: dict[str, str]


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[Any] = None
    how_to_fix: Optional[str] = None
