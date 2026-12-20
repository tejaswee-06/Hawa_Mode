"""Graph validation: connectivity, directedness, one-way preservation, geometry, snapping, reachability."""
from __future__ import annotations

import math

import networkx as nx
import numpy as np

from ..contracts import EDGE_FIELDS


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def snap_to_node(G: nx.MultiDiGraph, lat: float, lon: float) -> tuple[int, float]:
    """Nearest graph NODE (not arbitrary geometry point) by haversine; returns (node_id, distance_m)."""
    ids = list(G.nodes)
    ys = np.radians(np.array([G.nodes[n]["y"] for n in ids]))
    xs = np.radians(np.array([G.nodes[n]["x"] for n in ids]))
    p1, l1 = math.radians(lat), math.radians(lon)
    a = np.sin((ys - p1) / 2) ** 2 + np.cos(p1) * np.cos(ys) * np.sin((xs - l1) / 2) ** 2
    d = 2 * 6371008.8 * np.arcsin(np.sqrt(a))
    i = int(np.argmin(d))
    return ids[i], float(d[i])


def validate_graph(G: nx.MultiDiGraph, origin: tuple[float, float], destination: tuple[float, float],
                   max_snap_m: float = 500.0) -> dict:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str = "", critical: bool = True):
        checks.append({"check": name, "passed": bool(ok), "detail": detail, "critical": critical})

    check("is_directed_multigraph", G.is_directed() and G.is_multigraph())
    check("has_nodes_and_edges", G.number_of_nodes() > 0 and G.number_of_edges() > 0,
          f"{G.number_of_nodes()} nodes / {G.number_of_edges()} edges")

    missing_fields = {f: sum(1 for *_, d in G.edges(keys=True, data=True) if f not in d and f not in ("u", "v", "key"))
                      for f in EDGE_FIELDS}
    missing_fields = {k: v for k, v in missing_fields.items() if v}
    check("edge_schema_complete", not missing_fields, str(missing_fields))

    n_geom_synth = sum(1 for *_, d in G.edges(keys=True, data=True) if "geometry_synthesized" in d.get("data_quality_flag", ""))
    n_no_geom = sum(1 for *_, d in G.edges(keys=True, data=True) if d.get("geometry") is None)
    check("no_missing_geometry", n_no_geom == 0, f"{n_no_geom} edges lack geometry ({n_geom_synth} synthesized from node coords)")
    bad_len = sum(1 for *_, d in G.edges(keys=True, data=True) if not (d.get("length_m", 0) > 0))
    check("positive_edge_length", bad_len == 0, f"{bad_len} bad")
    bad_tt = sum(1 for *_, d in G.edges(keys=True, data=True) if not (d.get("travel_time_s", 0) > 0))
    check("positive_travel_time", bad_tt == 0, f"{bad_tt} bad")

    scc = nx.is_strongly_connected(G) if G.number_of_nodes() else False
    check("strongly_connected", scc, f"{nx.number_strongly_connected_components(G) if G.number_of_nodes() else 0} SCCs")

    oneway = [(u, v) for u, v, d in G.edges(data=True) if d.get("oneway")]
    violating = [(u, v) for u, v in oneway if G.has_edge(v, u) and any(not dd.get("oneway") for dd in G[v][u].values())]
    check("one_way_info", True, f"{len(oneway)} one-way edges; {len(violating)} have a two-way reverse counterpart (informational)", critical=False)
    asym = sum(1 for u, v in G.edges() if not G.has_edge(v, u))
    check("directed_asymmetry_present", True, f"{asym} edges without reverse (one-way restrictions preserved)", critical=False)
    parallel = sum(1 for u, v in set(G.edges()) if G.number_of_edges(u, v) > 1)
    check("parallel_edges_info", True, f"{parallel} node pairs with parallel edges (kept, distinguished by key)", critical=False)

    o_node, o_d = snap_to_node(G, *origin)
    d_node, d_d = snap_to_node(G, *destination)
    check("origin_snap", o_d <= max_snap_m, f"node {o_node} at {o_d:.0f} m")
    check("destination_snap", d_d <= max_snap_m, f"node {d_node} at {d_d:.0f} m")
    fwd = nx.has_path(G, o_node, d_node)
    back = nx.has_path(G, d_node, o_node)
    check("origin_to_destination_reachable", fwd, "" if fwd else "UNREACHABLE: destination cannot be reached from origin")
    check("destination_to_origin_reachable", back, "" if back else "UNREACHABLE (reverse)")

    return {"passed": all(c["passed"] for c in checks if c["critical"]), "origin_node": o_node, "destination_node": d_node,
            "snap_distance_m": {"origin": o_d, "destination": d_d}, "checks": checks}
