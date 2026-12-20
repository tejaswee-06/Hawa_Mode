"""Time-aware PM2.5 field: canonical records -> per-edge concentration at any time.

PM2.5_edge(t) = PM2.5_base(edge midpoint, t) x road_multiplier        (masterplan section 8)

* PM2.5_base: inverse-distance weighting over VALID anchors at each forecast hour
  (Tejaswee's IDW: power p=2, exact-match handling), then linear interpolation in
  time between the bracketing hours (Open-Meteo serves hourly values).
* Anchors are NOT independent roadside sensors: CAMS global is ~45 km, so all
  anchors usually resolve to one model cell. This is reported as
  `distinct_model_cells` and the `low-spatial-resolution` flag.
* Missing-data policy (masterplan 10C): never zero. If no valid anchor value
  exists at the needed time (gap, beyond forecast horizon, all invalid/stale),
  the edge receives a CONSERVATIVE FALLBACK = maximum valid base concentration
  in the loaded snapshot x road multiplier, flagged `fallback`, and it does not
  count towards coverage.
* Stale policy: records whose retrieval is older than HAWA_STALE_AFTER_HOURS are
  re-checked at READ time and excluded (Rahul's contract: stale rows are kept for
  audit but not used for routing).
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

from ..contracts.schemas import QUALITY_FALLBACK, QUALITY_VALID
from ..geospatial.geo import haversine_vec
from ..geospatial.graph_loader import RoadGraph

MAX_INTERPOLATION_GAP_S = 3 * 3600 + 1   # CAMS global native step is 3 h


def _parse_z(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


class NoEnvironmentalData(RuntimeError):
    """No usable PM2.5 data at all for the requested time window."""


@dataclass
class EnvironmentField:
    anchor_ids: list[str]
    anchor_lat: np.ndarray
    anchor_lon: np.ndarray
    times: np.ndarray                 # epoch seconds, sorted, unique
    values: np.ndarray                # anchors x times, NaN = no valid value
    counts: dict
    sources: list[str]
    retrieved_at_min: str | None
    retrieved_at_max: str | None
    model_domains: list[str]
    resolution: dict | None
    distinct_model_cells: int
    is_synthetic: bool
    idw_power: float = 2.0
    _cache: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ build
    @classmethod
    def from_records(cls, records: list[dict], now: datetime, stale_after_hours: float, idw_power: float = 2.0) -> "EnvironmentField":
        counts = {"records": len(records), "valid_used": 0, "missing": 0, "invalid": 0, "stale_excluded": 0, "other": 0}
        usable: list[dict] = []
        sources, domains, retrieved = set(), set(), []
        resolution = None
        cells = set()
        anchors: dict[str, tuple[float, float]] = {}
        for r in records:
            anchors.setdefault(r["anchor_id"], (float(r["latitude"]), float(r["longitude"])))
            flag = r.get("quality_flag")
            if flag == "missing":
                counts["missing"] += 1
                continue
            if flag == "invalid":
                counts["invalid"] += 1
                continue
            if flag == "stale":
                counts["stale_excluded"] += 1
                continue
            if flag != QUALITY_VALID or r.get("pm2_5_ug_m3") is None:
                counts["other"] += 1
                continue
            ra = _parse_z(r["retrieved_at"])
            if now - ra > timedelta(hours=stale_after_hours):
                counts["stale_excluded"] += 1
                continue
            pm = float(r["pm2_5_ug_m3"])
            if not math.isfinite(pm) or pm < 0:
                counts["invalid"] += 1
                continue
            usable.append(r)
            sources.add(r.get("source", "unknown"))
            domains.add(r.get("model_domain", "unknown"))
            retrieved.append(r["retrieved_at"])
            resolution = resolution or r.get("resolution")
            if r.get("resolved_latitude") is not None:
                cells.add((round(float(r["resolved_latitude"]), 4), round(float(r["resolved_longitude"]), 4)))
        counts["valid_used"] = len(usable)
        ids = sorted(anchors)
        idx = {a: i for i, a in enumerate(ids)}
        times = sorted({int(_parse_z(r["valid_time_utc"]).timestamp()) for r in usable})
        tidx = {t: i for i, t in enumerate(times)}
        values = np.full((len(ids), len(times)), np.nan)
        for r in usable:
            values[idx[r["anchor_id"]], tidx[int(_parse_z(r["valid_time_utc"]).timestamp())]] = float(r["pm2_5_ug_m3"])
        return cls(
            anchor_ids=ids,
            anchor_lat=np.array([anchors[a][0] for a in ids]),
            anchor_lon=np.array([anchors[a][1] for a in ids]),
            times=np.array(times, dtype=np.int64), values=values, counts=counts,
            sources=sorted(sources), retrieved_at_min=min(retrieved) if retrieved else None,
            retrieved_at_max=max(retrieved) if retrieved else None, model_domains=sorted(domains),
            resolution=resolution, distinct_model_cells=len(cells),
            is_synthetic=any("SYNTHETIC" in s.upper() for s in sources), idw_power=idw_power,
        )

    @property
    def has_data(self) -> bool:
        return self.times.size > 0 and bool(np.isfinite(self.values).any())

    @property
    def fallback_base(self) -> float | None:
        """Conservative fallback base concentration: max valid value in the snapshot."""
        return float(np.nanmax(self.values)) if self.has_data else None

    def horizon(self) -> dict:
        if not self.has_data:
            return {"start_utc": None, "end_utc": None, "hours": 0}
        s, e = int(self.times[0]), int(self.times[-1])
        fmt = lambda t: datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        return {"start_utc": fmt(s), "end_utc": fmt(e), "hours": round((e - s) / 3600, 2)}

    def metadata(self) -> dict:
        return {
            "sources": self.sources,
            "is_synthetic": self.is_synthetic,
            "retrieved_at_min": self.retrieved_at_min,
            "retrieved_at_max": self.retrieved_at_max,
            "model_domains": self.model_domains,
            "resolution": self.resolution,
            "anchors": len(self.anchor_ids),
            "distinct_model_cells": self.distinct_model_cells,
            "record_counts": self.counts,
            "forecast_horizon": self.horizon(),
            "spatial_method": f"inverse-distance weighting over valid anchors (p={self.idw_power}); "
                              "linear interpolation between forecast hours",
        }

    # ------------------------------------------------------------------ bind to graph
    def bind(self, graph: RoadGraph) -> "EdgeEnvironment":
        return EdgeEnvironment(self, graph)


class EdgeEnvironment:
    """EnvironmentField evaluated on the edge midpoints of one RoadGraph."""

    def __init__(self, env: EnvironmentField, graph: RoadGraph):
        self.env = env
        self.graph = graph
        E, A = graph.n_edges, len(env.anchor_ids)
        W = np.zeros((E, A))
        exact = np.zeros((E, A), dtype=bool)
        for a in range(A):
            d = haversine_vec(graph.mid_lat, graph.mid_lon, float(env.anchor_lat[a]), float(env.anchor_lon[a]))
            exact[:, a] = d < 1.0
            W[:, a] = 1.0 / np.maximum(d, 1.0) ** env.idw_power
        rows = exact.any(axis=1)
        if rows.any():
            W[rows] = exact[rows].astype(float)   # co-located anchor(s): use them only
        self.W = W
        self._hour_cache: dict[int, np.ndarray | None] = {}
        fb = env.fallback_base
        self.fallback_concentration = None if fb is None else fb * graph.road_multiplier

    def base_for_hour(self, h: int) -> np.ndarray | None:
        if h not in self._hour_cache:
            col = self.env.values[:, h]
            m = np.isfinite(col)
            if not m.any():
                self._hour_cache[h] = None
            else:
                w = self.W[:, m]
                den = w.sum(axis=1)
                with np.errstate(invalid="ignore", divide="ignore"):
                    base = (w @ col[m]) / den
                # edges whose only weighted anchors are invalid this hour fall back to plain mean
                bad = ~np.isfinite(base)
                if bad.any():
                    base[bad] = float(col[m].mean())
                self._hour_cache[h] = base
        return self._hour_cache[h]

    def _bracket(self, t: float) -> tuple[int, int, float] | None:
        T = self.env.times
        if T.size == 0 or t < T[0] or t > T[-1]:
            return None
        i = bisect.bisect_right(T.tolist(), t) - 1
        if T[i] == t or i == T.size - 1:
            return i, i, 0.0
        if T[i + 1] - T[i] > MAX_INTERPOLATION_GAP_S:
            return None
        return i, i + 1, (t - T[i]) / (T[i + 1] - T[i])

    def base_at(self, t: float) -> np.ndarray | None:
        """Base concentration for ALL edges at epoch time t (None if not covered)."""
        b = self._bracket(t)
        if b is None:
            return None
        i, j, f = b
        bi, bj = self.base_for_hour(i), self.base_for_hour(j)
        if bi is None or bj is None:
            return None
        return bi if i == j else (1 - f) * bi + f * bj

    def scenario_concentration(self, t: float) -> np.ndarray | None:
        """Frozen snapshot for one A* run: edge concentration at time t. None if no valid data at t."""
        base = self.base_at(t)
        if base is None:
            return None
        return base * self.graph.road_multiplier

    def edge_concentration_at(self, e: int, t: float) -> tuple[float | None, str]:
        """Concentration for one edge at epoch time t, with quality flag (valid | fallback | missing)."""
        b = self._bracket(t)
        if b is not None:
            i, j, f = b
            bi, bj = self.base_for_hour(i), self.base_for_hour(j)
            if bi is not None and bj is not None:
                base = bi[e] if i == j else (1 - f) * bi[e] + f * bj[e]
                return float(base * self.graph.road_multiplier[e]), QUALITY_VALID
        if self.fallback_concentration is not None:
            return float(self.fallback_concentration[e]), QUALITY_FALLBACK
        return None, "missing"
