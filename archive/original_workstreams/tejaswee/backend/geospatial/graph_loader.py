"""Load Hawa Mode's portable directed road-graph JSON format."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx


class GraphFormatError(ValueError):
    """Raised when a graph JSON file does not match the agreed schema."""


def load_graph_json(path: str | Path) -> nx.MultiDiGraph:
    """Load schema-v1 graph JSON into a directed NetworkX MultiDiGraph.

    Schema:
      {"schema_version": 1, "nodes": [{"id": "...", "x": lon, "y": lat}],
       "edges": [{"u": "...", "v": "...", "key": "...",
                  "length_m": number, "highway": string|list,
                  "geometry": [[lon, lat], ...]}]}

    Node identifiers are normalized to strings so JSON exports are stable.
    """
    graph_path = Path(path)
    try:
        payload = json.loads(graph_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise GraphFormatError(f"Cannot read graph file: {graph_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise GraphFormatError(f"Graph file is not valid JSON: {graph_path}") from exc

    if payload.get("schema_version") != 1:
        raise GraphFormatError("Unsupported graph schema_version; expected 1.")
    if not isinstance(payload.get("nodes"), list) or not isinstance(payload.get("edges"), list):
        raise GraphFormatError("Graph JSON must contain 'nodes' and 'edges' arrays.")

    graph = nx.MultiDiGraph(crs=payload.get("crs", "EPSG:4326"))
    graph.graph["metadata"] = payload.get("metadata", {})

    for index, node in enumerate(payload["nodes"]):
        try:
            node_id = str(node["id"])
            longitude = float(node["x"])
            latitude = float(node["y"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GraphFormatError(f"Invalid node at index {index}: {node!r}") from exc
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise GraphFormatError(f"Node {node_id} has invalid WGS84 coordinates.")
        graph.add_node(node_id, x=longitude, y=latitude)

    for index, edge in enumerate(payload["edges"]):
        try:
            u, v = str(edge["u"]), str(edge["v"])
            key = str(edge.get("key", index))
            length_m = float(edge.get("length_m", edge.get("length")))
        except (KeyError, TypeError, ValueError) as exc:
            raise GraphFormatError(f"Invalid edge at index {index}: {edge!r}") from exc
        if u not in graph or v not in graph:
            raise GraphFormatError(f"Edge {u}->{v} references a node not present in 'nodes'.")
        if length_m <= 0:
            raise GraphFormatError(f"Edge {u}->{v} must have positive length_m.")

        geometry = edge.get("geometry")
        if geometry is not None:
            try:
                geometry = [[float(point[0]), float(point[1])] for point in geometry]
            except (TypeError, ValueError, IndexError) as exc:
                raise GraphFormatError(f"Invalid geometry for edge {u}->{v}.") from exc
            if len(geometry) < 2:
                geometry = None

        attrs: dict[str, Any] = {
            "length_m": length_m,
            "highway": edge.get("highway", "unknown"),
            "geometry": geometry,
            "name": edge.get("name"),
            "oneway": edge.get("oneway", True),
            "access": edge.get("access"),
        }
        graph.add_edge(u, v, key=key, **attrs)

    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise GraphFormatError("Graph contains no routable nodes or edges.")
    if not graph.is_directed():  # defensive; graph is explicitly MultiDiGraph
        raise GraphFormatError("Road graph must be directed.")
    return graph
