# data/graph — REAL Mumbai road graph (generated on your machine)

`graph.json`, `graph.graphml`, `graph_edges.geojson`, `graph_meta.json` are produced from OpenStreetMap by:

    .venv\Scripts\python.exe -m backend.geospatial.extract_graph --out-dir data\graph

`RUN_HAWA_MODE.bat` offers to run this automatically when the graph is missing (needs internet access to the Overpass API, ~1-5 min).

**Status in this ZIP: NOT included.** The build environment had no network route to Overpass (HTTP 403 from the proxy), so no real graph could be extracted. No synthetic graph has been placed here — the clearly-labelled fixture lives in `data/fixtures/graph_FIXTURE/`.

Map data © OpenStreetMap contributors, ODbL 1.0 — https://www.openstreetmap.org/copyright
