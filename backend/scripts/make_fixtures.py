"""Build the clearly-labelled FIXTURE road graph used by tests and the fixture demo mode.

1. Writes a SYNTHETIC OpenStreetMap XML file (data/fixtures/synthetic_corridor_FIXTURE.osm):
   a 30 x 8 street grid laid over the Bandra-Goregaon bounding box, with a two-way
   primary spine, secondary cross streets, residential/tertiary streets, one-way
   streets, an unmapped class ('unclassified'), a way split into two highway tags
   (becomes a list after OSMnx simplification) and a parallel service road.
2. Runs the REAL extraction pipeline on it (OSMnx graph_from_xml -> largest strongly
   connected component -> enrichment -> validation -> GraphML/JSON/GeoJSON export)
   with --label-fixture, into data/fixtures/graph_FIXTURE/.

The street layout is invented. It is NOT the Mumbai road network.

    python scripts/make_fixtures.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ROWS, COLS = 30, 8
LAT0, LAT1 = 19.0560, 19.1690
LON0, LON1 = 72.8240, 72.8510


def node_id(r: int, c: int) -> int:
    return 1000 + r * 100 + c


def build_xml() -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<osm version="0.6" generator="hawa-mode make_fixtures.py (SYNTHETIC FIXTURE - NOT REAL OSM DATA)">']
    for r in range(ROWS):
        for c in range(COLS):
            lat = LAT0 + (LAT1 - LAT0) * r / (ROWS - 1)
            lon = LON0 + (LON1 - LON0) * c / (COLS - 1)
            lines.append(f'  <node id="{node_id(r, c)}" version="1" lat="{lat:.6f}" lon="{lon:.6f}"/>')
    # extra node for the split-tag way and the parallel service road
    lines.append(f'  <node id="999001" version="1" lat="{(LAT0 + (LAT1 - LAT0) * 10.5 / (ROWS - 1)):.6f}" lon="{LON0:.6f}"/>')
    lines.append(f'  <node id="999002" version="1" lat="{(LAT0 + (LAT1 - LAT0) * 5 / (ROWS - 1)) + 0.0006:.6f}" '
                 f'lon="{(LON0 + (LON1 - LON0) * 3.5 / (COLS - 1)):.6f}"/>')
    way = [10000]

    def add_way(nodes: list[int], tags: dict[str, str]) -> None:
        way[0] += 1
        lines.append(f'  <way id="{way[0]}" version="1">')
        for n in nodes:
            lines.append(f'    <nd ref="{n}"/>')
        for k, v in tags.items():
            lines.append(f'    <tag k="{k}" v={quoteattr(v)}/>')
        lines.append('  </way>')

    # north-south streets (columns)
    for c in range(COLS):
        col_nodes = [node_id(r, c) for r in range(ROWS)]
        if c == 0:
            # west coastal road, split into two tags around an extra degree-2 node (list after simplification)
            add_way(col_nodes[:11] + [999001], {"highway": "tertiary", "name": "Fixture Coastal Rd"})
            add_way([999001] + col_nodes[11:], {"highway": "residential", "name": "Fixture Coastal Rd North"})
        elif c == 3:
            add_way(col_nodes, {"highway": "primary", "name": "Fixture Spine Rd (primary)", "maxspeed": "40"})
        elif c == 5:
            add_way(col_nodes, {"highway": "secondary", "name": "Fixture Link Rd (secondary)"})
        elif c in (1, 6):
            # one-way pairs in opposite directions
            ordered = col_nodes if c == 1 else list(reversed(col_nodes))
            add_way(ordered, {"highway": "residential", "oneway": "yes", "name": f"Fixture One-way {c}"})
        elif c == 7:
            add_way(col_nodes, {"highway": "unclassified", "name": "Fixture East Lane (unmapped class)"})
        else:
            add_way(col_nodes, {"highway": "residential", "name": f"Fixture Street {c}"})
    # east-west streets (rows)
    for r in range(ROWS):
        row_nodes = [node_id(r, c) for c in range(COLS)]
        if r % 5 == 0:
            add_way(row_nodes, {"highway": "secondary", "name": f"Fixture Cross Rd {r}"})
        elif r % 5 == 2:
            add_way(row_nodes, {"highway": "tertiary", "name": f"Fixture Tertiary {r}"})
        else:
            add_way(row_nodes, {"highway": "residential", "name": f"Fixture Lane {r}"})
    # parallel service road between (5,3) and (5,4) via an extra node (parallel edge after simplification)
    add_way([node_id(5, 3), 999002, node_id(5, 4)], {"highway": "service", "name": "Fixture Service Loop"})
    lines.append('</osm>')
    return "\n".join(lines) + "\n"


def main() -> int:
    fixtures = ROOT / "data" / "fixtures"
    fixtures.mkdir(parents=True, exist_ok=True)
    xml_path = fixtures / "synthetic_corridor_FIXTURE.osm"
    xml_path.write_text(build_xml(), encoding="utf-8")
    print(f"wrote {xml_path}")
    from backend.geospatial.extract_graph import main as extract_main
    return extract_main(["--source", "osm-xml", "--xml", str(xml_path), "--out-dir",
                         str(fixtures / "graph_FIXTURE"), "--max-snap-m", "2000", "--label-fixture"])


if __name__ == "__main__":
    raise SystemExit(main())
