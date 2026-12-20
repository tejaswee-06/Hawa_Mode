"""FastAPI HTTP contract tests (TestClient; no network)."""
import pytest
from fastapi.testclient import TestClient

from backend.api import app as app_module


@pytest.fixture
def client(fixture_service):
    app_module.set_service(fixture_service)
    with TestClient(app_module.create_app(start_background=False)) as c:
        yield c
    app_module.set_service(None)


def test_meta_endpoints(client):
    assert client.get("/health").json()["graph_loaded"] is True
    assert client.get("/").json()["docs"] == "/docs"
    locs = client.get("/locations").json()
    names = {l["name"] for l in locs["locations"]}
    assert {"Bandra West", "Goregaon West"} <= names          # corridor endpoints always offered
    assert all(l["in_graph"] for l in locs["locations"])     # only localities that snap onto the graph
    assert locs["aliases"]["bandra"] == "Bandra West"
    g = client.get("/graph/status").json()
    assert g["loaded"] and g["is_fixture"] is True
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/route/compare", "/forecast/status", "/benchmark"} <= set(paths)


def test_route_compare_by_name_and_coordinates(client):
    r = client.post("/route/compare", json={"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_mode"] == "fixture" and "FIXTURE" in body["data_mode_warning"]
    assert body["fastest_route"]["leaflet_positions"] and body["cleanest_route"]["exposure_index_ug_h_m3"] > 0
    r2 = client.post("/route/compare", json={"origin": {"lat": 19.07, "lon": 72.83}, "destination": {"lat": 19.15, "lon": 72.84},
                                             "include_departure_windows": False, "include_segments": True})
    assert r2.status_code == 200 and r2.json()["departure_windows"] is None
    assert r2.json()["fastest_route"]["segments"][0]["quality_flag"] in ("valid", "fallback")


@pytest.mark.parametrize("payload,code", [
    ({"origin": {}, "destination": {"name": "Goregaon West"}}, 422),
    ({"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"}, "mode": "walk"}, 422),
    ({"origin": {"name": "Atlantis"}, "destination": {"name": "Goregaon West"}}, 400),
    ({"origin": {"lat": 18.90, "lon": 72.80}, "destination": {"name": "Goregaon West"}}, 422),
    ({"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"}, "departure_time": "tomorrow"}, 400),
])
def test_route_compare_errors(client, payload, code):
    r = client.post("/route/compare", json=payload)
    assert r.status_code == code, r.text


def test_forecast_status_and_ingest(client):
    st = client.get("/forecast/status").json()
    assert st["status"] == "ok" and st["anchor_count"] == 5 and "synthetic-fixture" in st["flags"]
    run = client.post("/ingest/run").json()
    assert run["fixture"] is True and run["status"] == "ok"


def test_benchmark_lifecycle(client):
    assert client.get("/benchmark").status_code == 404
    r = client.post("/benchmark/run", params={"pairs": 8, "seed": 1})
    assert r.status_code == 200 and r.json()["summary"]["pairs_succeeded"] == 8
    b = client.get("/benchmark").json()
    assert b["is_fixture"] is True and "NOT Mumbai" in b["warning"] and "pairs" not in b


def test_missing_graph_returns_503_with_fix(tmp_path):
    from backend.api.service import HawaService
    from tests.conftest import make_settings
    svc = HawaService(make_settings(tmp_path, graph_path=tmp_path / "nope" / "graph.json"))
    app_module.set_service(svc)
    with TestClient(app_module.create_app(start_background=False)) as c:
        r = c.post("/route/compare", json={"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"}})
    app_module.set_service(None)
    assert r.status_code == 503 and "extract_graph" in r.json()["how_to_fix"]
