"""THE graph loader used by routing, exposure, API, benchmark and Lambda.

Loads the portable `graph.json` exported by Rahul's extraction pipeline
(`{meta, nodes:[{id,lat,lon}], edges:[{..., geometry: GeoJSON LineString}]}`)
into an array-backed `RoadGraph`. For backward compatibility it also accepts
Tejaswee's original schema-v1 format (`{schema_version:1, nodes:[{id,x,y}], ...}`).

Design: edges are kept in a fixed order with NumPy attribute arrays so that a
per-scenario edge-cost vector can be computed once and handed to A* without
copying NetworkX graphs. Parallel edges are preserved (directed multigraph);
A* relaxes each parallel edge separately, which selects the cheapest one for
the active objective (same outcome as Tejaswee's `build_objective_digraph`).

No shapely / osmnx dependency at runtime.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np

from .geo import haversine_pairs, haversine_vec, polyline_midpoint
from .road_model import classify_highway, load_road_model


class GraphFormatError(ValueError):
    """Raised when a graph file does not match the agreed schema."""


class SnapError(ValueError):
    """Raised when a coordinate is too far from the road graph."""


@dataclass
class RoadGraph:
    node_ids: list[Any]
    node_lat: np.ndarray
    node_lon: np.ndarray
    edge_u: np.ndarray            # node index
    edge_v: np.ndarray            # node index
    edge_key: list[Any]
    edge_id: list[str]
    length_m: np.ndarray
    speed_kph: np.ndarray
    travel_time_s: np.ndarray
    road_multiplier: np.ndarray
    highway: list[str]
    road_class: list[str]
    name: list[str]
    oneway: np.ndarray
    flags: list[str]
    geometry: list[list[list[float]]]   # [[lon, lat], ...] per edge
    mid_lat: np.ndarray
    mid_lon: np.ndarray
    meta: dict = field(default_factory=dict)
    out_edges: list[list[int]] = field(default_factory=list)
    node_index: dict[Any, int] = field(default_factory=dict)

    # ------------------------------------------------------------------ basics
    @property
    def n_nodes(self) -> int:
        return len(self.node_ids)

    @property
    def n_edges(self) -> int:
        return len(self.edge_id)

    @property
    def graph_version(self) -> str:
        return str(self.meta.get("graph_version", "unknown"))

    @property
    def v_max_mps(self) -> float:
        speeds = self.speed_kph[np.isfinite(self.speed_kph) & (self.speed_kph > 0)]
        if speeds.size == 0:
            raise GraphFormatError("No positive speed values in graph.")
        return float(speeds.max()) / 3.6

    def heuristic_scale(self) -> float:
        """Admissibility guard: min over edges of length_m / straight-line(u, v).

        On a real OSMnx graph every edge length (sum along its geometry) is >= the
        straight-line distance between its end nodes, so this is ~1.0. If any
        input graph has shorter lengths than the straight line (bad/synthetic
        data), the heuristic is scaled down by this factor so it never
        overestimates. Capped at 1.0.
        """
        if not hasattr(self, "_h_scale"):
            straight = haversine_pairs(self.node_lat[self.edge_u], self.node_lon[self.edge_u],
                                       self.node_lat[self.edge_v], self.node_lon[self.edge_v])
            mask = straight > 1.0
            ratio = (self.length_m[mask] / straight[mask]) if mask.any() else np.array([1.0])
            self._h_scale = float(min(1.0, ratio.min())) if ratio.size else 1.0
        return self._h_scale

    # ------------------------------------------------------------------ snapping
    def snap(self, lat: float, lon: float, max_snap_m: float | None = None) -> tuple[int, float]:
        """Nearest graph NODE (not arbitrary geometry point); returns (node_index, distance_m)."""
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not (math.isfinite(lat) and math.isfinite(lon)):
            raise SnapError("Coordinates are outside WGS84 bounds.")
        d = haversine_vec(self.node_lat, self.node_lon, lat, lon)
        i = int(np.argmin(d))
        if max_snap_m is not None and d[i] > max_snap_m:
            raise SnapError(
                f"Point ({lat:.5f}, {lon:.5f}) is {d[i]:.0f} m from the nearest drivable graph node "
                f"(limit {max_snap_m:.0f} m). It is probably outside the Bandra West - Goregaon West corridor graph.")
        return i, float(d[i])

    def distances_to(self, node_idx: int) -> np.ndarray:
        """Straight-line distance (m) from every node to one node (for A* heuristics)."""
        return haversine_vec(self.node_lat, self.node_lon, float(self.node_lat[node_idx]), float(self.node_lon[node_idx]))

    # ------------------------------------------------------------------ conversions
    def to_networkx(self, cost: np.ndarray | None = None, weight: str = "cost") -> nx.MultiDiGraph:
        """MultiDiGraph view (node indices as ids) for Dijkstra cross-checks and validation."""
        G = nx.MultiDiGraph()
        for i in range(self.n_nodes):
            G.add_node(i, x=float(self.node_lon[i]), y=float(self.node_lat[i]))
        for e in range(self.n_edges):
            attrs = {"edge_index": e, "length_m": float(self.length_m[e]), "travel_time_s": float(self.travel_time_s[e])}
            if cost is not None:
                attrs[weight] = float(cost[e])
            G.add_edge(int(self.edge_u[e]), int(self.edge_v[e]), key=e, **attrs)
        return G

    def summary(self) -> dict:
        fallback = sum(1 for f in self.flags if "road_class_fallback" in f)
        return {
            "graph_version": self.graph_version,
            "source": self.meta.get("source"),
            "is_fixture": bool(self.meta.get("is_fixture", False)),
            "network_type": self.meta.get("network_type", "drive"),
            "n_nodes": self.n_nodes,
            "n_edges": self.n_edges,
            "one_way_edges": int(self.oneway.sum()),
            "road_class_fallback_edges": fallback,
            "v_max_kph": round(self.v_max_mps * 3.6, 3),
            "extracted_at": self.meta.get("extracted_at"),
            "osm_query_date": self.meta.get("osm_query_date"),
            "attribution": self.meta.get("attribution"),
            "bbox": {
                "min_lat": float(self.node_lat.min()), "max_lat": float(self.node_lat.max()),
                "min_lon": float(self.node_lon.min()), "max_lon": float(self.node_lon.max()),
            },
        }


def _flat(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ";".join(str(x) for x in v)
    return str(v)


def _coords_from_geometry(geom, u_ll, v_ll) -> tuple[list[list[float]], bool]:
    """Return ([[lon,lat],...], synthesized?) from GeoJSON dict, bare list, or None."""
    if isinstance(geom, dict) and geom.get("type") == "LineString":
        geom = geom.get("coordinates")
    if isinstance(geom, list) and len(geom) >= 2:
        try:
            return [[float(p[0]), float(p[1])] for p in geom], False
        except (TypeError, ValueError, IndexError) as exc:
            raise GraphFormatError("Invalid edge geometry coordinates.") from exc
    return [[u_ll[1], u_ll[0]], [v_ll[1], v_ll[0]]], True


def load_graph(path: str | Path, road_model: dict | None = None) -> RoadGraph:
    """Load graph.json (Rahul's export format, or Tejaswee's schema-v1) into a RoadGraph."""
    graph_path = Path(path)
    try:
        doc = json.loads(graph_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise GraphFormatError(f"Cannot read graph file {graph_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise GraphFormatError(f"Graph file is not valid JSON: {graph_path}") from exc
    return graph_from_document(doc, road_model)


def graph_from_document(doc: dict, road_model: dict | None = None) -> RoadGraph:
    if not isinstance(doc, dict) or not isinstance(doc.get("nodes"), list) or not isinstance(doc.get("edges"), list):
        raise GraphFormatError("Graph JSON must contain 'nodes' and 'edges' arrays.")
    if "meta" in doc:
        meta = dict(doc["meta"])
        fmt = "rahul-export"
    elif doc.get("schema_version") == 1:
        meta = dict(doc.get("metadata", {}))
        meta.setdefault("graph_version", "tejaswee-schema-v1")
        meta.setdefault("source", meta.get("source", "tejaswee-schema-v1"))
        fmt = "tejaswee-v1"
    else:
        raise GraphFormatError("Unsupported graph format: expected Rahul's {meta,nodes,edges} or schema_version 1.")
    meta["loader_format"] = fmt
    model = road_model or load_road_model()

    node_ids: list[Any] = []
    lat: list[float] = []
    lon: list[float] = []
    index: dict[Any, int] = {}
    for i, n in enumerate(doc["nodes"]):
        try:
            nid = n["id"]
            y = float(n["lat"] if "lat" in n else n["y"])
            x = float(n["lon"] if "lon" in n else n["x"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GraphFormatError(f"Invalid node at index {i}: {n!r}") from exc
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            raise GraphFormatError(f"Node {nid} has invalid WGS84 coordinates.")
        key = str(nid)
        if key in index:
            raise GraphFormatError(f"Duplicate node id {nid}.")
        index[key] = len(node_ids)
        node_ids.append(nid)
        lat.append(y)
        lon.append(x)
    if not node_ids:
        raise GraphFormatError("Graph contains no nodes.")

    cols: dict[str, list] = {k: [] for k in (
        "u", "v", "key", "edge_id", "length", "speed", "tt", "mult", "highway", "road_class", "name",
        "oneway", "flags", "geom", "mlat", "mlon")}
    for i, e in enumerate(doc["edges"]):
        try:
            su, sv = str(e["u"]), str(e["v"])
            length = float(e.get("length_m", e.get("length")))
        except (KeyError, TypeError, ValueError) as exc:
            raise GraphFormatError(f"Invalid edge at index {i}: {e!r}") from exc
        if su not in index or sv not in index:
            raise GraphFormatError(f"Edge {su}->{sv} references a node not present in 'nodes'.")
        if not (math.isfinite(length) and length > 0):
            raise GraphFormatError(f"Edge {su}->{sv} must have positive finite length_m.")
        ui, vi = index[su], index[sv]
        coords, synth = _coords_from_geometry(e.get("geometry"), (lat[ui], lon[ui]), (lat[vi], lon[vi]))
        flags = [f for f in str(e.get("data_quality_flag", "")).split(",") if f]
        speed = e.get("speed_kph")
        mult = e.get("road_multiplier")
        rclass = e.get("road_class")
        if speed is None or mult is None:
            rclass, mult_c, speed_c, cflags = classify_highway(e.get("highway"), model)
            speed = speed if speed is not None else speed_c
            mult = mult if mult is not None else mult_c
            flags += cflags
        speed = float(speed)
        mult = float(mult)
        if not (speed > 0 and math.isfinite(speed)):
            raise GraphFormatError(f"Edge {su}->{sv} has invalid speed_kph.")
        if not (mult > 0 and math.isfinite(mult)):
            raise GraphFormatError(f"Edge {su}->{sv} has invalid road_multiplier.")
        tt = e.get("travel_time_s")
        tt = float(tt) if tt is not None else length / (speed / 3.6)
        if synth and "geometry_synthesized" not in flags:
            flags.append("geometry_synthesized")
        key = e.get("key", i)
        mlat, mlon = polyline_midpoint(coords)
        cols["u"].append(ui); cols["v"].append(vi); cols["key"].append(key)
        cols["edge_id"].append(str(e.get("edge_id", f"{e['u']}-{e['v']}-{key}")))
        cols["length"].append(length); cols["speed"].append(speed); cols["tt"].append(tt); cols["mult"].append(mult)
        cols["highway"].append(_flat(e.get("highway")) or "unknown"); cols["road_class"].append(str(rclass or "unknown"))
        cols["name"].append(_flat(e.get("name"))); cols["oneway"].append(bool(e.get("oneway", False)))
        cols["flags"].append(",".join(sorted(set(f for f in flags if not f.startswith("pm25_")))))
        cols["geom"].append(coords); cols["mlat"].append(mlat); cols["mlon"].append(mlon)
    if not cols["u"]:
        raise GraphFormatError("Graph contains no edges.")

    g = RoadGraph(
        node_ids=node_ids, node_lat=np.array(lat), node_lon=np.array(lon),
        edge_u=np.array(cols["u"], dtype=np.int64), edge_v=np.array(cols["v"], dtype=np.int64),
        edge_key=cols["key"], edge_id=cols["edge_id"], length_m=np.array(cols["length"]),
        speed_kph=np.array(cols["speed"]), travel_time_s=np.array(cols["tt"]),
        road_multiplier=np.array(cols["mult"]), highway=cols["highway"], road_class=cols["road_class"],
        name=cols["name"], oneway=np.array(cols["oneway"], dtype=bool), flags=cols["flags"],
        geometry=cols["geom"], mid_lat=np.array(cols["mlat"]), mid_lon=np.array(cols["mlon"]), meta=meta,
        node_index=index,
    )
    out: list[list[int]] = [[] for _ in range(g.n_nodes)]
    for e_idx, ui in enumerate(g.edge_u.tolist()):
        out[ui].append(e_idx)
    g.out_edges = out
    if not np.all(np.isfinite(g.travel_time_s)) or np.any(g.travel_time_s <= 0):
        raise GraphFormatError("All edges need positive finite travel_time_s.")
    return g
