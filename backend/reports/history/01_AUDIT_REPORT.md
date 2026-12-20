# Hawa Mode — Pre-Integration Audit Report

Date: 2026-12-20. Written **before** any code was changed.

Inputs audited:

| Input | Contents |
|---|---|
| `Hawa_Mode_Tejaswee_Workstream_1.zip` | Routing, A*, IDW, road weights, route summary, AWS Lambda route handler, OSM notebook, SAM template, 5 test files, synthetic 4-node graph |
| `hawa-mode-rahul-pipeline_2.zip` | OSMnx extraction CLI, graph export/validation, Open-Meteo client, validators, collector, normalizer, S3/DynamoDB/CloudWatch adapters, Lambda handlers, SAM template (376 lines), 9 test files, 5-node fixture graph, synthetic Open-Meteo fixtures |
| `Hawa_Mode_Masterplan_1.pdf` | 34 pages, all read (sections 01–18, appendices A and B) |
| GitHub `tejaswee-06/Hawa_Mode` | Cloned read-only. **The repository is empty (no commits on `main`, no branches).** There is no existing frontend or backend code to preserve. |

Environment: Python 3.13 on Linux. Outbound access to `*.open-meteo.com` and `overpass-api.de` is **blocked** in this build environment (proxy returned HTTP 403 `connect_rejected`). PyPI was reachable.

## 1. Original tests, run independently

| Workstream | Command | Result |
|---|---|---|
| Tejaswee | `python -m pytest -q` | **35 passed** |
| Rahul | `python -m pytest` | **61 passed, 2 skipped** (the skipped tests are opt-in live-AWS tests) |
| Tejaswee demo | `python scripts/run_local_demo.py` | Ran. Fastest A→B→D, cleanest A→C→D on the **synthetic** 4-node graph |

The tests pass, but they only test each workstream on its own. **No test covered the integration between the two**, and both integration points below are broken.

## 2. Broken integrations (verified, not assumed)

### 2.1 Graph format: Rahul's `graph.json` cannot be loaded by Tejaswee's loader

Verified by calling Tejaswee's `load_graph_json()` on Rahul's fixture `graph.json`:

```
INCOMPATIBLE: GraphFormatError Unsupported graph schema_version; expected 1.
```

| Field | Rahul (producer) | Tejaswee (consumer) |
|---|---|---|
| Top level | `{meta, nodes, edges}`; `meta.schema_version = "1.0"` | `{schema_version: 1, nodes, edges}` |
| Node coords | `{id, lat, lon}` | `{id, x, y}` |
| Edge geometry | GeoJSON `{"type":"LineString","coordinates":[...]}` | bare `[[lon,lat],...]` list |
| Concentration field | `pm25_edge_ug_m3` | `pm25_edge` |

### 2.2 DynamoDB contract: Tejaswee's reader rejects every item Rahul writes

Verified with `moto` (`audit/check_ddb_contract.py`). Rahul's `DynamoStore.put_records()` wrote the synthetic snapshot; Tejaswee's `_latest_samples()` then read the same table:

```
Skipping malformed environmental item for anchor A05   (repeated for every item)
TEJ READER FAILS: RuntimeError No fresh valid environmental records found for anchors: A01, A02, A03, A04, A05
```

Causes:
- Tejaswee requires item attributes `latitude`, `longitude` and `validTime`. Rahul writes neither the coordinates nor `validTime`; the time is only in `SK` and `validTimeUtc`.
- Table names differ: `HawaMode-EnvironmentalSnapshots` (Tejaswee) vs `hawa-mode-env-snapshots` (Rahul).
- Anchor sets differ: `A01–A06` (Tejaswee) vs `A01–A05` (Rahul).

## 3. Conflicting implementations (duplicates that disagree)

| Concern | Tejaswee | Rahul | Conflict |
|---|---|---|---|
| Exposure unit | µg·**min**/m³ | µg·**h**/m³ | The masterplan and the brief require µg·h/m³ |
| Unknown road class | 1.00× / 18 km/h ("neutral") | 1.40× / 16 km/h (conservative) | The masterplan says unknown tags must not get a favourable class. A 1.00× multiplier is favourable compared with primary roads (1.40×) |
| `motorway` | falls to fallback | grouped with trunk/primary | Different behaviour |
| `highway` lists | first known tag | highest multiplier (conservative) | Different behaviour |
| Road model storage | hardcoded Python dict | `data/config/road_model.json` | Two sources of truth |
| Haversine | `exposure/idw.py` | `geospatial/graph_validation.py` | Duplicate |
| IDW | `exposure/idw.py` (raises when no data) | `exposure/edge_environment.py` (NaN + flag) | Duplicate, with different missing-data behaviour |
| Graph loader | `geospatial/graph_loader.py` (no shapely) | `geospatial/graph_export.load_graph_json` (needs shapely) | Duplicate, incompatible formats |
| Route exposure | `exposure/route_exposure.py` | `exposure/exposure_calculator.py` | Duplicate |
| Snapping | Python O(V) loop, no distance limit | NumPy vectorised, returns distance | Duplicate |

## 4. Incorrect or incomplete code

### Tejaswee
1. **Coverage is always 100 %.** `summarize_route` counts an edge as uncovered only when `data_quality` is `missing`, `stale` or `fallback_missing`, but nothing ever sets those values. The coverage number is therefore misleading.
2. **No per-edge missing-data policy.** IDW either raises (no samples) or assigns a value. There is no fallback flag in the API response.
3. **Only one frozen snapshot.** A single forecast hour is used for the whole route. There is no time-dependent exposure and no six-hour departure scoring (documented as out of scope).
4. **The route API cannot run without AWS.** The graph comes from S3 and the samples from DynamoDB. There is no local mode, no FastAPI, and no `/forecast/status` or `/benchmark`.
5. **A* logging is incomplete.** Only `nodes_expanded` is recorded. Queue pops, runtime, distance and travel time are missing.
6. **Dijkstra validation is too small.** It was only run on a 4-node graph.
7. Requirements use version ranges, not pins.
8. `RUN_HAWA_MODE.bat` only opens a Jupyter notebook or menu. It does not start a backend.
9. The snap distance is not reported or limited, so a far-away point snaps silently.

### Rahul
1. **Storage is hard-wired to AWS** (`S3Store`, `DynamoStore`). Nothing runs without AWS, and the tests use `moto` only.
2. **No real Mumbai graph.** Overpass was unreachable when the ZIP was made. `data/graph/` is correctly left empty and the fixture is clearly labelled.
3. **Open-Meteo was never called live.** The client was tested only with injected HTTP responses.
4. Quality-flag set: `valid | missing | invalid | stale`. The brief also requires `fallback` and `low-spatial-resolution`. `low-spatial-resolution` exists only in the `flags` list.
5. Staleness is evaluated once, at normalisation time. A reader hours later still sees `valid`.
6. No API, no departure scoring, no ML, no benchmark.
7. `moto` and `cfn-lint` are unpinned in `requirements-dev.txt`.

## 5. Working code worth preserving

| Module | Source | Decision |
|---|---|---|
| A* with lazy heap, reopening, stale-entry check | Tejaswee `routing/astar.py` | **Keep**, add instrumentation |
| Parallel-edge collapse to an objective DiGraph | Tejaswee `routing/astar.py` | **Keep** |
| Admissible heuristics (v_max, C_min) | Tejaswee `routing/astar.py` | **Keep**, convert to µg·h/m³ |
| Polyline midpoint, route geometry, Leaflet positions | Tejaswee `route_service.py`, `route_exposure.py` | **Keep** |
| Open-Meteo client (stdlib, retries, backoff, Retry-After) | Rahul `ingestion/open_meteo_client.py` | **Keep as is** |
| Validators (unit, timezone, structure, range; never zero) | Rahul `ingestion/validators.py` | **Keep** |
| Collector (idempotent per UTC hour, manifest) | Rahul `ingestion/collector.py` | **Keep**, write through a storage interface |
| Normalizer (canonical record) | Rahul `ingestion/normalizer.py` | **Keep**, write through a storage interface, add flags |
| OSMnx extraction, enrichment, export, validation | Rahul `geospatial/*` | **Keep** as the authoritative graph pipeline |
| Road model JSON (conservative fallback) | Rahul `data/config/road_model.json` | **Keep** as the single road model |
| S3 / DynamoDB / CloudWatch adapters, Lambda handlers | Rahul `aws/*`, `lambdas/*` | **Keep** for later deployment |
| SAM template (ingestion) | Rahul `infrastructure/template.yaml` | **Keep**, add the route API from Tejaswee's template |
| Route Lambda handler | Tejaswee `api/lambda_handler.py` | **Replace** with a thin handler over the unified service (the original reader is incompatible, see 2.2). The original is archived. |

## 6. Missing deliverables (against the brief and masterplan)

- A real Mumbai graph: **blocked here** (no Overpass access). The extraction runs on the user's machine.
- Live Open-Meteo ingestion: **blocked here**. It runs on the user's machine.
- Local storage adapters (filesystem + SQLite)
- A unified canonical schema shared by every module
- FastAPI server with `/route/compare`, `/forecast/status`, `/benchmark` and Swagger
- Time-dependent exposure and six-hour departure scoring
- ML evaluation pipeline (persistence, Ridge, RF, GBR; chronological split, rolling origin)
- 100-OD benchmark harness
- One-click Windows launcher that starts the API, and a test launcher
- Integration tests across both workstreams

## 7. Integration decisions taken

1. **Graph format:** Rahul's `graph.json` (`meta/nodes{lat,lon}/edges{GeoJSON}`) is authoritative. The unified loader also accepts Tejaswee's schema-v1 format for backward compatibility. Runtime loading does not need shapely.
2. **Exposure unit:** µg·h/m³ everywhere (`exposure_index_ug_h_m3`).
3. **Road model:** Rahul's JSON with the conservative fallback (1.40× / 16 km/h). It is configurable and is the only road model.
4. **Environmental schema:** Rahul's normalised record is canonical. `quality_flag` ∈ {`valid`, `missing`, `stale`, `fallback`, `invalid`}. `quality_flags` (list) always contains `low-spatial-resolution` for CAMS global.
5. **Storage:** an `ObjectStore` interface (raw/curated) with local-filesystem and S3 implementations, and a `SnapshotStore` interface (latest snapshot) with SQLite and DynamoDB implementations. The backend is chosen with `HAWA_STORAGE_BACKEND=local|aws`.
6. **Missing PM2.5 policy:** never zero. When there is no valid anchor value at a needed time, the edge gets a conservative fallback (the maximum valid concentration in the snapshot × the road multiplier). It is flagged `fallback` and excluded from coverage. When there is no valid data at all, the cleanest route is reported as unavailable.
7. **Search vs evaluation:** each A* run uses one frozen departure snapshot (masterplan §10D). Reported time-dependent exposure looks up PM2.5 at each edge's estimated entry time. The two are labelled separately.
