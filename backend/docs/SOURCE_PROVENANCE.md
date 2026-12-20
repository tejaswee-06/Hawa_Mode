# Where each module came from

| Integrated module | Origin | What changed |
|---|---|---|
| `backend/routing/astar.py` | Tejaswee `routing/astar.py` | Edge-indexed multigraph search, vectorised heuristics, instrumentation (pops/pushes/runtime), µg·h/m³, admissibility guard |
| `backend/routing/route_service.py` | Tejaswee `routing/route_service.py` | Rebuilt on RoadGraph + EnvironmentField; time-dependent evaluation; verdict/tolerance |
| `backend/exposure/exposure.py` | Tejaswee `route_exposure.py` + Rahul `exposure_calculator.py` | Merged; coverage now real; unit µg·h/m³ |
| `backend/exposure/environment.py` | Tejaswee `idw.py` + Rahul `edge_environment.py` | One IDW; time interpolation; fallback policy; read-time staleness |
| `backend/geospatial/graph_loader.py` | Tejaswee `graph_loader.py` | Reads Rahul's export (fixes audit 2.1) + schema-v1; array-backed |
| `backend/geospatial/geo.py` | Tejaswee `haversine_m` + Rahul vectorised snapping | Single implementation |
| `backend/geospatial/{extract_graph,graph_export,graph_validation,road_model}.py` | Rahul | GeoJSON export, fixture label, UTF-8 I/O, failure messages; road model rejects favourable fallback |
| `backend/ingestion/{open_meteo_client,validators}.py` | Rahul | unchanged logic |
| `backend/ingestion/{collector,normalizer}.py` | Rahul | write through storage interfaces; `quality_flags`, `resolution` |
| `backend/ingestion/pipeline.py`, `synthetic.py` | new | local end-to-end run; labelled synthetic generator |
| `backend/storage/*` | new (keys from Rahul) | local filesystem + SQLite; common interfaces |
| `backend/aws/{s3_storage,dynamodb_storage,cloudwatch_metrics}.py` | Rahul | implement interfaces; Dynamo item now readable by route reader (fixes audit 2.2) |
| `backend/aws/lambdas/{collector,normalizer}_handler.py` | Rahul | import paths |
| `backend/aws/lambdas/route_api_handler.py` | replaces Tejaswee `api/lambda_handler.py` | thin adapter over HawaService |
| `backend/api/*`, `backend/departure/*`, `backend/benchmark/*`, `backend/forecasting/*` | new | — |
| `infrastructure/template.yaml` | Rahul template + Tejaswee route API | merged, cfn-lint clean |
| `tests/unit/test_rahul_*.py` | Rahul tests | ported to the unified modules |
| `tests/unit/test_astar.py`, `test_road_model.py`, … | intent ported from Tejaswee tests | rewritten for the unified API |

The original Tejaswee/Rahul ZIP contents were integrated earlier (their suites passed: 35 and 61 + 2 skipped) and are not shipped again in this release. Shreya's workstream is integrated under `backend/intelligence/` (see `../docs/INTEGRATION_MAP.md`).
