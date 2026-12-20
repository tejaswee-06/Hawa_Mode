"""Run Hawa Mode routing against synthetic fixtures (not real Mumbai data)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.geospatial.graph_loader import load_graph_json
from backend.routing.route_service import compare_routes



def main() -> None:
    graph = load_graph_json(ROOT / "assets" / "sample_graph.json")
    samples = json.loads((ROOT / "assets" / "sample_environmental_samples.json").read_text(encoding="utf-8"))
    result = compare_routes(
        graph,
        origin={"lat": 19.0, "lon": 72.8},
        destination={"lat": 19.0, "lon": 72.82},
        samples=samples,
    )
    output = ROOT / "assets" / "demo_route_result.json"
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "fastest_nodes": result["fastest_route"]["nodes"],
        "cleanest_nodes": result["cleanest_route"]["nodes"],
        "fastest_duration_min": round(result["fastest_route"]["duration_min"], 2),
        "cleanest_duration_min": round(result["cleanest_route"]["duration_min"], 2),
        "exposure_reduction_percent": round(result["comparison"]["exposure_reduction_percent"], 2),
        "saved_to": str(output.relative_to(ROOT)),
        "fixture_warning": "Synthetic demonstration data, not real Mumbai measurements.",
    }, indent=2))


if __name__ == "__main__":
    main()
