# Handoff evidence (what each teammate can run today)
All commands run from repo root after `pip install -r requirements.txt`. Real Mumbai graph is **pending** (Rahul must run the extraction); until then use the clearly-labelled fixtures.

## Tejaswee (routing)
- Contract: `docs/DATA_CONTRACTS.md` §1, fields in `backend/contracts.py`.
- Proof it is consumable: `python -m pytest backend/tests/test_routing_contract.py -v` (A* with `routing_bounds` == Dijkstra on the fixture graph; heuristic never overestimates).
- Load without osmnx: `from backend.geospatial.graph_export import load_graph_json; G = load_graph_json("data/graph/graph.json")`.
- Attach a snapshot: `attach_environment(G, records, valid_time)`; use `routing_bounds(G)["safe_c_min_ug_m3"]` and `v_max_kph` for heuristics. Missing PM2.5 = NaN + `pm25_missing` flag (decide exclude/fallback; never zero).
- Fixture graph for development: `data/fixtures/graph_FIXTURE_ONLY/` (5 nodes, NOT Mumbai).
## Sohana (frontend)
- Freshness: S3 `curated/latest.json` → `{curated_key, retrieved_at, records, anchors}`. Sample records: `data/fixtures/normalized_snapshot_SYNTHETIC.jsonl` (label as demo fixture in UI).
- Must show: `model_resolution` (~45 km, 3-hourly), `low-spatial-resolution`, quality flags, OSM attribution (`graph_meta.json → attribution`).
## Shreya (forecast/benchmark)
- Time series: curated JSONL per UTC hour (`quality_flag` ∈ valid/missing/invalid/stale; use only `valid`). Synthetic sample for harness development only.
- `past_days` ≤ 92 via `HAWA_PAST_DAYS`; inspect real coverage first; archived forecasts are not independent ground truth.
- Scoring helper: `backend.exposure.exposure_calculator.route_exposure` / `time_dependent_route_exposure`.
