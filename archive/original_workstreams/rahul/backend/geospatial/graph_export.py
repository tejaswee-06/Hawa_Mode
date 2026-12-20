"""Edge enrichment + GraphML/JSON export + JSON loader for routing consumers (no osmnx needed to consume)."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx
from shapely.geometry import LineString, mapping, shape

from ..config import SCHEMA_VERSION
from ..contracts import EDGE_FIELDS
from .road_model import classify_highway

NAN = float("nan")


def _flat(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ";".join(str(x) for x in v)
    return str(v)


def edge_id(u, v, k) -> str:
    return f"{u}-{v}-{k}"


def enrich_graph(G: nx.MultiDiGraph, model: dict) -> nx.MultiDiGraph:
    """Add the full edge schema. PM2.5 fields start unassigned (NaN) - never zero."""
    for u, v, k, d in G.edges(keys=True, data=True):
        flags: list[str] = []
        geom = d.get("geometry")
        if geom is None:
            geom = LineString([(G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])])
            flags.append("geometry_synthesized")
        cname, mult, speed, cflags = classify_highway(d.get("highway"), model)
        flags += cflags
        length = float(d.get("length", NAN))
        if not (length > 0):
            flags.append("invalid_length")
        d.update({
            "edge_id": edge_id(u, v, k), "geometry": geom,
            "highway": _flat(d.get("highway")), "name": _flat(d.get("name")),
            "oneway": bool(d.get("oneway", False)), "access": _flat(d.get("access")),
            "maxspeed": _flat(d.get("maxspeed")), "road_class": cname,
            "length_m": length, "speed_kph": speed,
            "travel_time_s": length / (speed / 3.6) if length > 0 else NAN,
            "road_multiplier": mult,
            "pm25_base_ug_m3": NAN, "pm25_edge_ug_m3": NAN, "exposure_cost": NAN,
            "data_quality_flag": ",".join(sorted(set(flags + ["pm25_unassigned"]))),
        })
    return G


def _num(x):
    return None if (x is None or (isinstance(x, float) and math.isnan(x))) else x


def iter_edge_dicts(G: nx.MultiDiGraph):
    for u, v, k, d in sorted(G.edges(keys=True, data=True), key=lambda t: (t[0], t[1], t[2])):
        out = {
            "edge_id": d["edge_id"], "u": u, "v": v, "key": k,
            "geometry": mapping(d["geometry"]), "highway": d["highway"], "name": d["name"], "oneway": d["oneway"],
            "access": d["access"], "maxspeed": d["maxspeed"], "road_class": d.get("road_class"),
            "length_m": _num(d["length_m"]), "speed_kph": d["speed_kph"], "travel_time_s": _num(d["travel_time_s"]),
            "road_multiplier": d["road_multiplier"], "pm25_base_ug_m3": _num(d["pm25_base_ug_m3"]),
            "pm25_edge_ug_m3": _num(d["pm25_edge_ug_m3"]), "exposure_cost": _num(d.get("exposure_cost", NAN)),
            "data_quality_flag": d["data_quality_flag"],
        }
        yield out


def graph_version(G: nx.MultiDiGraph) -> str:
    h = hashlib.sha256()
    for u, v, k, d in sorted(G.edges(keys=True, data=True), key=lambda t: (t[0], t[1], t[2])):
        h.update(f"{u}|{v}|{k}|{round(d['length_m'], 2)}|{d['highway']}|{d['oneway']}\n".encode())
    return h.hexdigest()[:12]


def routing_bounds(G: nx.MultiDiGraph) -> dict:
    """Heuristic parameters for the routing engineer (admissibility contract, masterplan section 10)."""
    speeds = [d["speed_kph"] for *_, d in G.edges(keys=True, data=True)]
    conc = [d["pm25_edge_ug_m3"] for *_, d in G.edges(keys=True, data=True)]
    known = [c for c in conc if not math.isnan(c)]
    fully = len(known) == len(conc) and len(conc) > 0
    c_min = min(known) if known else None
    return {
        "v_max_kph": max(speeds) if speeds else None,
        "c_min_ug_m3": c_min, "pm25_fully_covered": fully,
        "safe_c_min_ug_m3": c_min if (fully and c_min and c_min > 0) else 0.0,
        "heuristic_note": "Use safe_c_min_ug_m3 for the clean heuristic; 0.0 => zero heuristic (Dijkstra-equivalent).",
    }


def build_meta(G, *, polygon_wkt: str, extracted_at: datetime, source: str, osmnx_version: str, validation: dict | None = None) -> dict:
    return {
        "schema_version": SCHEMA_VERSION, "graph_version": graph_version(G),
        "extracted_at": extracted_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "osm_query_date": extracted_at.astimezone(timezone.utc).strftime("%Y-%m-%d"),
        "source": source, "network_type": "drive", "directed": True, "osmnx_version": osmnx_version,
        "bounding_polygon_wkt": polygon_wkt, "n_nodes": G.number_of_nodes(), "n_edges": G.number_of_edges(),
        "edge_fields": list(EDGE_FIELDS),
        "assumptions": "road multipliers and speeds are heuristic assumptions (data/config/road_model.json); travel time is modelled free-flow, not live traffic",
        "attribution": "© OpenStreetMap contributors, ODbL 1.0 https://www.openstreetmap.org/copyright",
        "routing_bounds": routing_bounds(G), "validation": validation,
    }


def _json_default(o):
    """OSMnx/numpy values (int64, float32, bool_) are not JSON serializable by default."""
    import numpy as np
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return None if np.isnan(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def export_json(G, path: Path | str, meta: dict) -> None:
    doc = {"meta": meta,
           "nodes": [{"id": n, "lat": d["y"], "lon": d["x"]} for n, d in sorted(G.nodes(data=True))],
           "edges": list(iter_edge_dicts(G))}
    Path(path).write_text(json.dumps(doc, separators=(",", ":"), default=_json_default))


def export_graphml(G, path: Path | str) -> None:
    import osmnx as ox
    ox.save_graphml(G, filepath=str(path))


def load_graph_json(path: Path | str) -> nx.MultiDiGraph:
    """Rebuild a directed MultiDiGraph from graph.json (what the routing engine can use without osmnx)."""
    doc = json.loads(Path(path).read_text())
    G = nx.MultiDiGraph(**{"graph_version": doc["meta"]["graph_version"], "crs": "epsg:4326"})
    for n in doc["nodes"]:
        G.add_node(n["id"], x=n["lon"], y=n["lat"])
    for e in doc["edges"]:
        attrs = {k: v for k, v in e.items() if k not in ("u", "v", "key", "geometry")}
        attrs["geometry"] = shape(e["geometry"])
        for f in ("pm25_base_ug_m3", "pm25_edge_ug_m3", "exposure_cost"):
            if attrs.get(f) is None:
                attrs[f] = NAN
        G.add_edge(e["u"], e["v"], key=e["key"], **attrs)
    return G


GRAPHML_EDGE_DTYPES = {
    "length_m": float, "speed_kph": float, "travel_time_s": float, "road_multiplier": float,
    "pm25_base_ug_m3": float, "pm25_edge_ug_m3": float, "exposure_cost": float, "oneway": bool,
    "u": int, "v": int, "key": int,
}


def load_graphml_typed(path: Path | str) -> nx.MultiDiGraph:
    """osmnx.load_graphml returns unknown attrs as strings; this restores numeric/bool types for our schema."""
    import osmnx as ox
    return ox.load_graphml(str(path), edge_dtypes={k: v for k, v in GRAPHML_EDGE_DTYPES.items() if k not in ("u", "v", "key")})
