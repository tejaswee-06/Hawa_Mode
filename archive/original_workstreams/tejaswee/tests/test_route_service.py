import json
from pathlib import Path

import pytest

from backend.geospatial.graph_loader import load_graph_json, GraphFormatError
from backend.routing.route_service import compare_routes, RouteInputError

ROOT = Path(__file__).resolve().parents[1]


def load_fixture():
    graph = load_graph_json(ROOT / "assets" / "sample_graph.json")
    samples = json.loads((ROOT / "assets" / "sample_environmental_samples.json").read_text())
    return graph, samples


def test_end_to_end_returns_fastest_and_cleanest_different_routes():
    graph, samples = load_fixture()
    result = compare_routes(
        graph,
        {"lat": 19.0, "lon": 72.8},
        {"lat": 19.0, "lon": 72.82},
        samples,
    )
    assert result["fastest_route"]["nodes"] == ["A", "B", "D"]
    assert result["cleanest_route"]["nodes"] == ["A", "C", "D"]
    assert result["fastest_route"]["duration_s"] < result["cleanest_route"]["duration_s"]
    assert result["cleanest_route"]["exposure_index_ug_min_m3"] < result["fastest_route"]["exposure_index_ug_min_m3"]
    assert result["comparison"]["exposure_reduction_percent"] > 0
    assert result["fastest_route"]["coverage_percent"] == pytest.approx(100.0)
    assert result["fastest_route"]["geometry"]["type"] == "LineString"
    assert result["fastest_route"]["leaflet_positions"][0] == [19.0, 72.8]


def test_route_response_is_json_serializable():
    graph, samples = load_fixture()
    result = compare_routes(graph, {"lat": 19, "lon": 72.8}, {"lat": 19, "lon": 72.82}, samples)
    encoded = json.dumps(result)
    assert '"fastest_route"' in encoded


def test_bad_origin_is_rejected():
    graph, samples = load_fixture()
    with pytest.raises(RouteInputError):
        compare_routes(graph, {"lat": 500, "lon": 10}, {"lat": 19, "lon": 72.82}, samples)


def test_missing_samples_is_rejected_not_zero_filled():
    graph, _ = load_fixture()
    with pytest.raises(RouteInputError):
        compare_routes(graph, {"lat": 19, "lon": 72.8}, {"lat": 19, "lon": 72.82}, [])


def test_graph_loader_rejects_unknown_schema(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"schema_version":99,"nodes":[],"edges":[]}')
    with pytest.raises(GraphFormatError):
        load_graph_json(path)
