# data/graph

`graph.graphml`, `graph.json`, `graph_meta.json` are produced by:

    python -m backend.geospatial.extract_graph --out-dir data/graph      # needs internet access to the Overpass API

**Status:** NOT yet generated in this repo — the build sandbox had no route to Overpass/Open-Meteo. Run the command above on your
machine (≈1–3 min for the corridor), commit the three files, and tell Tejaswee the `graph_version` printed at the end.
A tiny offline fixture graph (5 nodes, NOT Mumbai) lives in `data/fixtures/graph_FIXTURE_ONLY/` for unit tests only.
