# Integration Report — Tejaswee + Rahul → one backend

Date: 2026-12-20. Audit before changes: `01_AUDIT_REPORT.md`.

## 1. What was integrated

**Rahul's data path**
- Open-Meteo client → collector → raw store → normalizer → curated store → snapshot store.
- Now storage-agnostic: local filesystem + SQLite by default, S3 + DynamoDB through configuration.

**Tejaswee's route path**
- graph loader → edge PM2.5 → fastest A* / lowest-exposure A* → route metrics → API.
- Now consumes Rahul's graph export and Rahul's canonical records directly.

**The join**
- `backend/api/service.py::HawaService` is the single integration point. It is used by FastAPI, the Lambda handler, the benchmark and the tests.
- Data flow:

```
Open-Meteo → Collector → raw store → Normalizer → curated store → snapshot store
  → EnvironmentField (+ RoadGraph) → exposure → fastest A* → lowest-exposure A* → departure scoring → response
```

## 2. Integration defects fixed (from the audit)

| # | Defect (verified) | Fix | Evidence |
|---|---|---|---|
| 2.1 | Tejaswee's loader rejected Rahul's `graph.json` | `graph_loader.py` reads Rahul's format (authoritative) and schema-v1 | `test_graph_loader.py`; `test_rahul_graph.py::test_exports_roundtrip` exports with Rahul's code and loads with the unified loader |
| 2.2 | Tejaswee's DynamoDB reader rejected every item Rahul wrote | Single `SnapshotStore` interface; the Dynamo item carries coordinates, times and the full canonical record; the route path reads canonical records only | `test_lambda_and_aws_compat.py::test_aws_backend_writer_and_route_reader_agree` (moto) |
| 3 | µg·min/m³ vs µg·h/m³ | µg·h/m³ everywhere | `test_hand_calculated_two_edge_route_units` |
| 3 | Unknown road class favourable (1.00×) | Single road model with a conservative fallback (1.40× / 16 km/h). The loader refuses a favourable fallback. | `test_road_model.py` |
| 3 | Duplicate haversine / IDW / loaders / exposure | One implementation each (`geo.py`, `environment.py`, `graph_loader.py`, `exposure.py`) | `docs/SOURCE_PROVENANCE.md` |
| 4 (T1) | Coverage always 100 % | Coverage = time/length on valid (non-fallback) data | `test_missing_values_are_never_zero_and_fall_back_conservatively`, `test_missing_provider_values_surface_as_fallback` |
| 4 (T3) | One frozen snapshot only | Time-dependent evaluation + six-hour departure scoring | `test_departure_scoring.py` |
| 4 (T4, R1) | AWS needed to run | Local storage + FastAPI; no AWS imports on the local path | `test_api.py`, uvicorn smoke run (section 5) |
| 4 (T5) | Missing A* logs | explored nodes, queue pops/pushes, runtime, cost, distance, time | `test_instrumentation_fields` |
| 4 (T9) | Silent far snapping | `snap_distance_m` returned; > 1000 m rejected | `test_snap_returns_distance_and_enforces_limit`, API 422 test |
| 4 (R5) | Staleness only at write time | Re-checked at read time | `test_stale_snapshot_is_not_used` |

## 3. Canonical contracts (one each)

- **Graph edge schema:** `backend/contracts/schemas.py::EDGE_FIELDS`.
- **Environmental record:** `RECORD_FIELDS`. `quality_flag` ∈ {valid, missing, stale, fallback, invalid}; `quality_flags` always contains `low-spatial-resolution`.
- **API:** `backend/contracts/api_models.py` (pydantic). Sample responses are validated against it.
- No other schema definitions exist in `backend/`.

## 4. What is real vs fixture in this ZIP

| Item | Real | Fixture (labelled) |
|---|---|---|
| Road graph | Not included: Overpass was unreachable from the build environment. `RUN_HAWA_MODE.bat` builds it on your PC. | `data/fixtures/graph_FIXTURE/`: invented street grid run through the real OSMnx pipeline (`meta.is_fixture = true`) |
| PM2.5 / weather | Fetched live on your PC at startup and hourly | Rahul's synthetic Open-Meteo-shaped payloads (tests); `SYNTHETIC-FIXTURE` records (demo mode) |
| Benchmark | Run on your PC: `scripts/run_benchmark.py` | `reports/benchmark/benchmark_latest_fixture.*` (warning embedded) |
| ML | Run on your PC: `scripts/run_ml_evaluation.py --fetch-history` | none. Synthetic series are used only to test the code path. No accuracy is reported. |

Fixture data can never be shown silently:
- every fixture response carries `data_mode = "fixture"`, `data_mode_warning`, and a `quality_warnings` entry;
- the fixture graph sets `graph.is_fixture = true`;
- `scripts/check_setup.py --graph` refuses a fixture graph placed in `data/graph/`.

## 5. Local run evidence (this build environment)

| Check | Result |
|---|---|
| `uvicorn` fixture mode, port 8011 | `/health` ok; `/docs` 200; `POST /route/compare` 200 (`status ok`, verdict `no_meaningful_difference`, engine 12 ms); `/forecast/status` ok, 60 h horizon, 5 anchors |
| `uvicorn` live mode, no graph, no internet | `/health` reports `graph_loaded=false`; `POST /route/compare` → 503 with `how_to_fix`; ingestion run recorded as `failed` with the proxy error (no crash, no fabricated data) |
| Fixture extraction (real OSMnx path) | 236 nodes / 820 edges, strongly connected, 58 one-way edges without illegal reverse, 2 parallel-edge pairs |
| Scale check (synthetic 22,500 nodes / 89,400 edges) | load 0.57 s; route compare 97 ms; six departure windows 282 ms |
| Ingestion Lambda bundle | 140 KB, imports without numpy/pandas/shapely/fastapi |
| SAM template | `cfn-lint` exit 0 |

## 6. GitHub

The repository was cloned read-only and found **empty**. Nothing was pushed. See `docs/GITHUB_INTEGRATION.md`.

## 7. AWS

Postponed by instruction. No AWS authentication, MCP calls, resources or charges. Templates, adapters and handlers are kept, and the storage switch is tested under moto only.
