"""Application service: the single integration point between Rahul's data pipeline and
Tejaswee's routing engine. Used by the FastAPI app, the AWS Lambda route handler,
the benchmark script and the tests.

    Open-Meteo -> Collector -> raw store -> Normalizer -> curated store -> snapshot store
      -> EnvironmentField (+ graph) -> exposure -> fastest A* / cleanest A* -> response
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ..config import (ANCHORS, CORRIDOR_ID, NAMED_LOCATIONS, OSM_ATTRIBUTION, PROJECT_ROOT, Settings, get_settings,
                      resolve_location_name)
from ..contracts.schemas import LOW_SPATIAL_RESOLUTION
from ..departure.scoring import score_departures
from ..exposure.environment import EnvironmentField
from ..geospatial.graph_loader import GraphFormatError, RoadGraph, SnapError, load_graph
from ..geospatial.road_model import load_road_model, model_summary
from ..ingestion.pipeline import run_ingestion
from ..ingestion.synthetic import synthetic_records
from ..logging_utils import get_logger, log_event
from ..routing.route_service import compare_routes, iso_pair
from ..storage.factory import make_metrics, make_object_store, make_snapshot_store

log = get_logger("hawa.service")
KOLKATA = ZoneInfo("Asia/Kolkata")

FIXTURE_WARNING = ("FIXTURE MODE: synthetic graph and synthetic PM2.5 values for software demonstration only. "
                   "These are NOT real Mumbai roads or Open-Meteo observations.")

ASSUMPTIONS = [
    "Road graph: OpenStreetMap drive network (OSMnx network_type='drive'); directed edges and one-way restrictions preserved.",
    "Travel times are modelled free-flow times from fixed road-class speeds (trunk/primary 30, secondary 24, tertiary 20, "
    "residential 16 km/h; unmapped classes 16 km/h). They are not live traffic ETAs.",
    "PM2.5_edge = PM2.5_base x road_multiplier. Multipliers (1.40 / 1.15 / 0.95 / 0.75; unmapped 1.40) are declared "
    "heuristics, not measured emission factors.",
    "PM2.5_base comes from the Open-Meteo Air Quality API (CAMS global, ~45 km, 3-hourly native), interpolated to edge "
    "midpoints by inverse-distance weighting over corridor anchors and linearly in time. Anchors are not roadside sensors.",
    "Exposure index E = sum(C_e x t_e) with t_e in hours, unit µg·h/m³. It is a comparative concentration-time index, "
    "not an absorbed or inhaled dose and not a medical risk.",
    "Green route: A* minimising E over a frozen snapshot at the departure time (costs fixed during each search). "
    "Reported exposure is evaluated time-dependently at each edge's estimated entry time.",
    "Missing PM2.5 is never treated as zero: edges without valid forecast data at their entry time use a conservative "
    "fallback (max valid concentration in the snapshot x multiplier), are flagged and excluded from coverage.",
    "Differences smaller than the declared relative tolerance are reported as not meaningful.",
    "Estimated inhaled mass (secondary, display only) = exposure index x a constant minute ventilation "
    "(HAWA_VENTILATION_M3_PER_MIN, default 0.0125 m³/min). It is not an absorbed dose; a constant ventilation never "
    "changes which route is lower.",
    "Departure windows use the same Open-Meteo CAMS forecast. The CPCB-trained ML model is a station-level model and is "
    "never attached to road edges; it is shown separately and only runs live when its inputs are fresh.",
]


class ServiceError(Exception):
    def __init__(self, status_code: int, error: str, how_to_fix: str | None = None, detail=None):
        super().__init__(error)
        self.status_code, self.error, self.how_to_fix, self.detail = status_code, error, how_to_fix, detail

    def body(self) -> dict:
        return {"error": self.error, "how_to_fix": self.how_to_fix, "detail": self.detail}


def parse_departure(value: str | None, now: datetime | None = None) -> datetime:
    if value is None or str(value).strip() == "":
        return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ServiceError(400, "departure_time must be an ISO-8601 timestamp, e.g. 2026-12-20T09:00:00+05:30") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KOLKATA)
    return dt.astimezone(timezone.utc)


class HawaService:
    def __init__(self, settings: Settings | None = None, reports_dir: Path | None = None):
        self.settings = settings or get_settings()
        self.reports_dir = Path(reports_dir) if reports_dir else PROJECT_ROOT / "reports"
        self.road_model = load_road_model()
        self.store = make_object_store(self.settings)
        self.snapshots = make_snapshot_store(self.settings)
        self.metrics_factory = lambda: make_metrics(self.settings)
        self.graph: RoadGraph | None = None
        self.graph_error: str | None = None
        self._env_cache: dict = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self.last_ingestion: dict | None = None

    # ------------------------------------------------------------------ graph
    def load_graph(self) -> RoadGraph | None:
        path = Path(self.settings.graph_path)
        if not path.exists() and self.settings.storage_backend == "aws":
            try:
                import boto3
                path = Path("/tmp/hawa_graph.json")
                boto3.client("s3", region_name=self.settings.region).download_file(
                    self.settings.bucket, self.settings.graph_s3_key, str(path))
            except Exception as exc:  # noqa: BLE001
                self.graph_error = f"Graph not found locally and S3 download failed: {exc}"
                return None
        if not path.exists():
            self.graph_error = f"Road graph not found at {path}"
            return None
        try:
            t0 = time.perf_counter()
            self.graph = load_graph(path, self.road_model)
            self.graph_error = None
            log_event(log, "graph_loaded", nodes=self.graph.n_nodes, edges=self.graph.n_edges,
                      version=self.graph.graph_version, seconds=round(time.perf_counter() - t0, 2))
        except GraphFormatError as exc:
            self.graph_error = f"Road graph at {path} is invalid: {exc}"
            self.graph = None
        return self.graph

    def require_graph(self) -> RoadGraph:
        if self.graph is None:
            self.load_graph()
        if self.graph is None:
            raise ServiceError(
                503, self.graph_error or "Road graph not loaded",
                how_to_fix=("Generate the real Mumbai graph (needs internet): "
                            "python -m backend.geospatial.extract_graph --out-dir data/graph  "
                            "(RUN_HAWA_MODE.bat offers this), or start in fixture demo mode with HAWA_DATA_MODE=fixture."))
        return self.graph

    # ------------------------------------------------------------------ ingestion
    def ingest(self, force: bool = False, http_get=None, now: datetime | None = None, sleep=None) -> dict:
        if self.settings.data_mode == "fixture":
            return self.refresh_fixture_snapshot(force=True, now=now)
        run = run_ingestion(self.settings, self.store, self.snapshots, self.metrics_factory(), http_get=http_get,
                            force=force, now=now, sleep=sleep)
        self.last_ingestion = run
        self._env_cache.clear()
        return run

    def refresh_fixture_snapshot(self, force: bool = False, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        runs = self.snapshots.latest_runs(1)
        if not force and runs and runs[0].get("fixture") and \
                now - datetime.strptime(runs[0]["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) < timedelta(minutes=30):
            return runs[0]
        recs = synthetic_records(now, hours_back=12, hours_forward=48)
        res = self.snapshots.put_records(recs, now, ttl_hours=self.settings.hot_ttl_hours)
        run = {"run_id": f"fixture-{int(now.timestamp())}", "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
               "status": "ok", "fixture": True, "records": res["written"], "source": "SYNTHETIC-FIXTURE",
               "warning": FIXTURE_WARNING}
        self.snapshots.record_run(run)
        self.last_ingestion = run
        self._env_cache.clear()
        return run

    def start_background_ingestion(self) -> None:
        """Ingest once at startup (non-blocking) and then every HAWA_INGEST_INTERVAL_MIN minutes."""
        s = self.settings
        if s.data_mode == "fixture":
            self.refresh_fixture_snapshot()
            return
        if not s.ingest_on_startup and s.ingest_interval_min <= 0:
            return

        def loop():
            if s.ingest_on_startup:
                self._safe_ingest()
            while s.ingest_interval_min > 0 and not self._stop.wait(s.ingest_interval_min * 60):
                self._safe_ingest()

        threading.Thread(target=loop, name="hawa-ingestion", daemon=True).start()

    def _safe_ingest(self) -> None:
        try:
            run = self.ingest()
            log_event(log, "scheduled_ingestion", status=run.get("status"))
        except Exception as exc:  # noqa: BLE001
            log_event(log, "scheduled_ingestion_failed", logging.ERROR, error=str(exc))

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ environment
    def environment(self, start: datetime, end: datetime, now: datetime | None = None) -> EnvironmentField:
        now = now or datetime.now(timezone.utc)
        key = (start.replace(minute=0, second=0, microsecond=0), end.replace(minute=0, second=0, microsecond=0),
               int(now.timestamp() // 300))
        with self._lock:
            if key not in self._env_cache:
                if len(self._env_cache) > 32:
                    self._env_cache.clear()
                recs = self.snapshots.query_all(key[0] - timedelta(hours=3), key[1] + timedelta(hours=3), now)
                recs = self._mode_filter(recs)
                self._env_cache[key] = EnvironmentField.from_records(recs, now, self.settings.stale_after_hours,
                                                                    self.settings.idw_power)
            return self._env_cache[key]

    # ------------------------------------------------------------------ helpers
    def _mode_filter(self, recs: list[dict]) -> list[dict]:
        """Defence in depth: live mode never uses synthetic records, even if some reached the store."""
        if self.settings.data_mode == "live":
            return [r for r in recs if "SYNTHETIC" not in str(r.get("source", "")).upper()]
        return recs

    def resolve_point(self, point: dict) -> dict:
        name = point.get("name")
        if point.get("lat") is not None and point.get("lon") is not None:
            return {"name": name, "lat": float(point["lat"]), "lon": float(point["lon"]), "resolved_from": "coordinates"}
        key = resolve_location_name(name)
        if key is None:
            raise ServiceError(400, f"Unknown location name {name!r}.",
                               how_to_fix=f"Use one of {sorted(n.title() for n in NAMED_LOCATIONS)} or pass lat/lon.")
        lat, lon = NAMED_LOCATIONS[key]
        return {"name": key.title(), "lat": lat, "lon": lon, "resolved_from": "named corridor locality (approximate point)"}

    # ------------------------------------------------------------------ route compare
    def compare(self, req: dict, now: datetime | None = None) -> dict:
        t_start = time.perf_counter()
        s = self.settings
        if req.get("mode", "drive") != "drive":
            raise ServiceError(400, "Only mode='drive' is supported by this MVP.")
        graph = self.require_graph()
        if s.data_mode == "fixture":
            self.refresh_fixture_snapshot(now=now)
        origin, dest = self.resolve_point(req["origin"]), self.resolve_point(req["destination"])
        try:
            o_idx, o_d = graph.snap(origin["lat"], origin["lon"], s.max_snap_m)
            d_idx, d_d = graph.snap(dest["lat"], dest["lon"], s.max_snap_m)
        except SnapError as exc:
            raise ServiceError(422, str(exc), how_to_fix="Pick points inside the Bandra West - Goregaon West corridor.") from exc
        if o_idx == d_idx:
            raise ServiceError(422, "Origin and destination snap to the same road-graph node.")
        dep = parse_departure(req.get("departure_time"), now)
        dep_epoch = dep.timestamp()
        n_cand = s.departure_candidates if req.get("include_departure_windows", True) else 1
        env = self.environment(dep - timedelta(hours=1), dep + timedelta(hours=n_cand + 3), now)
        edge_env = env.bind(graph) if env.has_data else None

        from ..routing.astar import NoRouteError
        try:
            result = compare_routes(graph, edge_env, o_idx, d_idx, dep_epoch, tolerance=s.uncertainty_tolerance,
                                    include_segments=bool(req.get("include_segments", False)))
        except NoRouteError as exc:
            raise ServiceError(422, "No directed drive route exists between these points.", detail=str(exc)) from exc

        departure = None
        if req.get("include_departure_windows", True):
            departure = score_departures(graph, edge_env, o_idx, d_idx, dep_epoch,
                                         _edge_indices(graph, result["fastest_route"]),
                                         candidates=s.departure_candidates, tolerance=s.uncertainty_tolerance,
                                         min_coverage=s.min_coverage)

        warnings = list(result["warnings"])
        if s.data_mode == "fixture":
            warnings.insert(0, FIXTURE_WARNING)
        if graph.meta.get("is_fixture"):
            warnings.insert(0, "The loaded road graph is a FIXTURE, not the real Mumbai OSM graph.")
        if env.has_data:
            warnings.append(f"PM2.5 source model resolution is coarse ({LOW_SPATIAL_RESOLUTION}, ~45 km); "
                            f"{env.distinct_model_cells or 'unknown'} distinct model cell(s) cover the {len(env.anchor_ids)} anchors. "
                            "Route differences come mainly from road-class multipliers.")
        if env.counts["stale_excluded"]:
            warnings.append(f"{env.counts['stale_excluded']} stale record(s) were excluded (older than "
                            f"{s.stale_after_hours:g} h). Run ingestion to refresh.")
        fr, cr = result["fastest_route"], result["cleanest_route"]
        v_m3_h = s.ventilation_m3_per_min * 60.0
        for r in (fr, cr):
            if r is not None:
                idx = r.get("exposure_index_ug_h_m3")
                r["estimated_inhaled_mass_ug"] = round(idx * v_m3_h, 3) if idx is not None else None
                r["inhaled_mass_assumption"] = (f"constant minute ventilation {s.ventilation_m3_per_min} m³/min; "
                                                "simplified estimate, not an absorbed dose")
        if departure is not None:
            from ..intelligence.advisory_bridge import departure_confidence
            departure["confidence_status"] = departure_confidence(departure)
        status = "ok" if cr is not None else "partial"
        response = {
            "status": status,
            "data_mode": s.data_mode,
            "data_mode_warning": FIXTURE_WARNING if s.data_mode == "fixture" else None,
            "request": {
                "origin": {**origin, "snapped_node": str(graph.node_ids[o_idx]), "snap_distance_m": round(o_d, 1)},
                "destination": {**dest, "snapped_node": str(graph.node_ids[d_idx]), "snap_distance_m": round(d_d, 1)},
                "departure": iso_pair(dep_epoch),
                "mode": "drive",
            },
            "fastest_route": fr,
            "cleanest_route": cr,
            "comparison": result["comparison"],
            "departure_windows": departure,
            "data_coverage": {
                "fastest_time_fraction": fr["coverage_time_fraction"],
                "fastest_length_fraction": fr["coverage_length_fraction"],
                "cleanest_time_fraction": cr["coverage_time_fraction"] if cr else None,
                "cleanest_length_fraction": cr["coverage_length_fraction"] if cr else None,
                "definition": "Fraction of route travel time / length whose PM2.5 came from valid forecast data "
                              "(not fallback). It is model coverage, not roadside sensor coverage.",
                "environmental_records": env.counts,
            },
            "source_metadata": {
                "environment": env.metadata(),
                "graph": graph.summary(),
                "road_model": model_summary(self.road_model),
                "attribution": {"map_data": OSM_ATTRIBUTION,
                                "air_quality": "Open-Meteo Air Quality API (CAMS), https://open-meteo.com/en/docs/air-quality-api",
                                "weather": "Open-Meteo Weather Forecast API, https://open-meteo.com/en/docs"},
            },
            "quality_warnings": warnings,
            "assumptions": ASSUMPTIONS,
            "engine": {"total_runtime_ms": round((time.perf_counter() - t_start) * 1000, 2),
                       "uncertainty_tolerance": s.uncertainty_tolerance, "idw_power": s.idw_power,
                       "exposure_unit": "µg·h/m³"},
            "forecast_source": {
                "route_exposure": "open-meteo-cams" if env.has_data else "unavailable",
                "ml_station_model_used": False,
                "note": ("Road-edge PM2.5 comes only from the Open-Meteo CAMS forecast. The CPCB station model is not "
                         "attached to road edges (see GET /forecast/model)."),
            },
        }
        if req.get("include_advisory", True):
            from ..intelligence.advisory_bridge import advisory_for_result
            try:
                response["advisory"] = advisory_for_result(response, s, req.get("language", "en"))
            except Exception as exc:  # noqa: BLE001 - routing must never depend on the advisory
                log_event(log, "advisory_failed", logging.WARNING, error=type(exc).__name__)
                response["advisory"] = {"explanation": None, "source": "unavailable", "fallback_reason": type(exc).__name__}
        response["engine"]["total_runtime_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
        return response

    # ------------------------------------------------------------------ status
    def forecast_status(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        s = self.settings
        if s.data_mode == "fixture":
            self.refresh_fixture_snapshot(now=now)
        recs = self._mode_filter(self.snapshots.query_all(now - timedelta(hours=48), now + timedelta(days=8), now))
        env = EnvironmentField.from_records(recs, now, s.stale_after_hours, s.idw_power)
        latest = max((r["retrieved_at"] for r in recs), default=None)
        age = None
        if latest:
            age = (now - datetime.strptime(latest, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() / 3600
        per_anchor = {}
        for r in recs:
            a = per_anchor.setdefault(r["anchor_id"], {"anchor_id": r["anchor_id"], "latitude": r["latitude"],
                                                       "longitude": r["longitude"], "resolved_latitude": r.get("resolved_latitude"),
                                                       "resolved_longitude": r.get("resolved_longitude"),
                                                       "records": 0, "valid": 0, "missing": 0, "invalid": 0})
            a["records"] += 1
            q = r.get("quality_flag")
            if q in a:
                a[q] += 1
        if not recs:
            status = "no_data"
        elif env.has_data:
            status = "ok"
        else:
            status = "stale"
        flags = [LOW_SPATIAL_RESOLUTION] if recs else []
        if env.is_synthetic:
            flags.append("synthetic-fixture")
        return {
            "status": status,
            "data_mode": s.data_mode,
            "data_mode_warning": FIXTURE_WARNING if s.data_mode == "fixture" else None,
            "corridor_id": CORRIDOR_ID,
            "latest_retrieved_at": latest,
            "data_age_hours": round(age, 2) if age is not None else None,
            "stale_after_hours": s.stale_after_hours,
            "forecast_horizon": env.horizon(),
            "anchor_count": len(per_anchor) or len(ANCHORS),
            "anchors": sorted(per_anchor.values(), key=lambda a: a["anchor_id"]),
            "distinct_model_cells": env.distinct_model_cells,
            "missing_records": env.counts["missing"],
            "invalid_records": env.counts["invalid"],
            "stale_records": env.counts["stale_excluded"],
            "valid_records_used": env.counts["valid_used"],
            "sources": env.sources,
            "resolution": env.resolution,
            "flags": flags,
            "last_ingestion_runs": [_short_run(r) for r in self.snapshots.latest_runs(3)],
            "storage": {"backend": s.storage_backend, "objects": self.store.describe(), "snapshots": self.snapshots.describe()},
            "how_to_refresh": "POST /ingest/run (live mode needs internet access to *.open-meteo.com)",
            "ml_forecast": self.ml_summary(now),
            "data_source_strategy": _strategy({"has_data": env.has_data}),
        }

    def ml_summary(self, now: datetime | None = None) -> dict:
        """CPCB-trained ML status, never allowed to break the Open-Meteo status endpoint."""
        try:
            from ..intelligence.strategy import ml_decision
            return ml_decision(now)
        except ImportError as exc:
            return {"decision": "not_packaged", "live_station_forecast_allowed": False, "used_for_route_exposure": False,
                    "reasons": [f"The CPCB ML layer is not included in this deployment ({exc.name})."]}
        except Exception as exc:  # noqa: BLE001
            return {"decision": "unavailable", "live_station_forecast_allowed": False, "used_for_route_exposure": False,
                    "reasons": [f"ML layer could not be inspected: {type(exc).__name__}: {exc}"]}

    def graph_status(self) -> dict:
        g = self.graph or self.load_graph()
        if g is None:
            return {"loaded": False, "error": self.graph_error, "expected_path": str(self.settings.graph_path),
                    "how_to_fix": "python -m backend.geospatial.extract_graph --out-dir data/graph (needs internet)"}
        return {"loaded": True, **g.summary(), "path": str(self.settings.graph_path)}

    # ------------------------------------------------------------------ benchmark
    def benchmark_path(self) -> Path:
        return self.reports_dir / "benchmark" / f"benchmark_latest_{self.settings.data_mode}.json"

    def cached_benchmark(self) -> dict | None:
        p = self.benchmark_path()
        if not p.exists() and self.settings.storage_backend == "aws":
            # In Lambda the benchmark produced offline is read from s3://<bucket>/<HAWA_REPORTS_S3_PREFIX>.
            import os
            prefix = os.environ.get("HAWA_REPORTS_S3_PREFIX", "benchmarks/")
            try:
                import boto3
                p = Path("/tmp") / p.name
                if not p.exists():
                    boto3.client("s3", region_name=self.settings.region).download_file(
                        self.settings.bucket, f"{prefix}{p.name}", str(p))
            except Exception:  # noqa: BLE001 - no benchmark uploaded yet -> 404 from the endpoint
                return None
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def run_benchmark(self, n_pairs: int = 100, seed: int = 42, departure_time: str | None = None,
                      now: datetime | None = None) -> dict:
        from ..benchmark.od_benchmark import run_benchmark
        graph = self.require_graph()
        if self.settings.data_mode == "fixture":
            self.refresh_fixture_snapshot(now=now)
        dep = parse_departure(departure_time, now)
        env = self.environment(dep - timedelta(hours=1), dep + timedelta(hours=4), now)
        if not env.has_data:
            raise ServiceError(503, "No valid environmental snapshot available for the benchmark.",
                               how_to_fix="Run ingestion first: POST /ingest/run or python scripts/run_ingestion.py")
        try:
            res = run_benchmark(graph, env.bind(graph), dep.timestamp(), n_pairs=n_pairs, seed=seed,
                                tolerance=self.settings.uncertainty_tolerance, data_mode=self.settings.data_mode)
        except RuntimeError as exc:
            raise ServiceError(503, str(exc)) from exc
        p = self.benchmark_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        res["chart_series"] = _chart_series(res)
        try:
            from ..benchmark.charts import write_charts, write_pairs_csv
            res["outputs"] = {"json": str(p.relative_to(self.reports_dir.parent)) if self.reports_dir.parent in p.parents else str(p),
                              "csv": str(write_pairs_csv(res, p.with_name(p.stem.replace("benchmark_latest", "benchmark_pairs") + ".csv"))),
                              "charts": write_charts(res, p.parent / "figures")}
        except Exception as exc:  # noqa: BLE001 - charts are optional evidence, never block the benchmark
            res["outputs"] = {"error": f"{type(exc).__name__}: {exc}"}
        p.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        return res


def _chart_series(res: dict) -> dict:
    """Compact, chart-ready series for the frontend (measured values only)."""
    ch, pen = [], []
    for r in res.get("pairs", []):
        ef, ec = r["fastest"]["exposure_time_dependent"], r["cleanest"]["exposure_time_dependent"]
        if ef and ec is not None and ef > 0:
            ch.append(round((ef - ec) / ef * 100.0, 3))
            pen.append(round((r["cleanest"]["duration_s"] - r["fastest"]["duration_s"]) / 60.0, 3))
    return {"exposure_change_percent": ch, "time_penalty_min": pen,
            "latency_ms": [round(r["latency_ms"], 3) for r in res.get("pairs", [])]}


def _strategy(env_meta: dict) -> dict:
    from ..intelligence.strategy import data_source_strategy
    return data_source_strategy(env_meta)


def _edge_indices(graph: RoadGraph, route: dict) -> list[int]:
    lookup = getattr(graph, "_edge_lookup", None)
    if lookup is None:
        lookup = {eid: i for i, eid in enumerate(graph.edge_id)}
        graph._edge_lookup = lookup
    return [lookup[e] for e in route["edge_ids"]]


def _short_run(r: dict) -> dict:
    return {k: r.get(k) for k in ("run_id", "created_at", "status", "fixture", "records")} | (
        {"errors": (r.get("collection") or {}).get("errors")} if r.get("collection") else {})
