"""Standalone graph extraction CLI.

  python -m backend.geospatial.extract_graph --out-dir data/graph                 # live Overpass (needs internet)
  python -m backend.geospatial.extract_graph --source osm-xml --xml data/fixtures/mini_corridor.osm --out-dir /tmp/g

Directed drive graph, largest strongly-connected component, controlled speed/multiplier model, GraphML + JSON export.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx
from shapely.geometry import LineString, Polygon

from ..config import DESTINATION, ORIGIN
from .graph_export import build_meta, enrich_graph, export_graphml, export_json
from .graph_validation import validate_graph
from .road_model import load_road_model


def corridor_polygon(origin=ORIGIN, destination=DESTINATION, buffer_deg: float = 0.03) -> Polygon:
    """Buffered corridor (lon, lat order for shapely). 0.03 deg ~ 3.3 km buffer at Mumbai's latitude."""
    return LineString([(origin[1], origin[0]), (destination[1], destination[0])]).buffer(buffer_deg)


def extract(source: str = "overpass", *, xml_path: str | None = None, polygon: Polygon | None = None,
            road_model: dict | None = None) -> tuple[nx.MultiDiGraph, Polygon, str]:
    import osmnx as ox
    polygon = polygon or corridor_polygon()
    if source == "overpass":
        G = ox.graph_from_polygon(polygon, network_type="drive", simplify=True, retain_all=False)
    elif source == "osm-xml":
        if not xml_path:
            raise ValueError("--xml is required for source osm-xml")
        G = ox.graph_from_xml(xml_path, simplify=True, retain_all=False)
    else:
        raise ValueError(f"unknown source {source}")
    G = ox.truncate.largest_component(G, strongly=True)  # guarantees routability in both directions
    G = enrich_graph(G, road_model or load_road_model())
    return G, polygon, ox.__version__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["overpass", "osm-xml"], default="overpass")
    ap.add_argument("--xml")
    ap.add_argument("--out-dir", default="data/graph")
    ap.add_argument("--buffer-deg", type=float, default=0.03)
    ap.add_argument("--max-snap-m", type=float, default=500.0)
    ap.add_argument("--upload-s3", action="store_true", help="also upload to s3://$HAWA_BUCKET/graphs/<version>/")
    a = ap.parse_args(argv)

    started = datetime.now(timezone.utc)
    G, poly, ox_version = extract(a.source, xml_path=a.xml, polygon=corridor_polygon(buffer_deg=a.buffer_deg))
    report = validate_graph(G, ORIGIN, DESTINATION, a.max_snap_m)
    for c in report["checks"]:
        print(("PASS" if c["passed"] else "FAIL"), c["check"], c["detail"])
    if not report["passed"]:
        print("Graph validation FAILED; nothing exported.", file=sys.stderr)
        return 2
    meta = build_meta(G, polygon_wkt=poly.wkt, extracted_at=started, source=a.source, osmnx_version=ox_version, validation=report)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    export_graphml(G, out / "graph.graphml")
    export_json(G, out / "graph.json", meta)
    (out / "graph_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"exported graph {meta['graph_version']} ({meta['n_nodes']} nodes, {meta['n_edges']} edges) -> {out}")
    if a.upload_s3:
        import boto3
        from ..aws.s3_storage import S3Store, graph_key
        from ..config import get_settings
        s = get_settings()
        store = S3Store(boto3.client("s3", region_name=s.region), s.bucket)
        for f in ("graph.graphml", "graph.json", "graph_meta.json"):
            store.upload_file(str(out / f), graph_key(meta["graph_version"], f))
        print(f"uploaded to s3://{s.bucket}/graphs/{meta['graph_version']}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
