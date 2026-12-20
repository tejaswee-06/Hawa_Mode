# Integration map — `HawaMode.zip` + `HAWA_MODE_SHREYA_CPCB_ML_FINAL.zip` → one application

Baseline verified before any change: main backend **135 passed / 5 skipped** of 140 (one of them, `test_stale_snapshot_is_not_used`, later turned out to depend on the wall clock and fails after 14:30 UTC — fixed), Shreya's workstream **126 passed** (both offline). Final unified backend: **221 passed / 5 skipped (opt-in live tests)**, 226 collected.

## Final ownership per module

| Capability | Authoritative implementation (final path) | From | Decision |
|---|---|---|---|
| API entry point | `backend/backend/api/app.py` (+ `site.py` for website) | main | **One FastAPI app.** Shreya's `app/main.py` removed; her routes re-implemented as `backend/api/intelligence.py` on the same app |
| Road graph, A*, exposure maths | `backend/{geospatial,routing,exposure}` | main | kept; segments now carry `positions` + `road_name` for the map overlay |
| Open-Meteo ingestion, snapshot store | `backend/ingestion`, `backend/storage` | main | kept; collector uses an injected clock for `retrieved_at` (fixed a clock-dependent test) |
| **Departure engine** | `backend/departure/scoring.py` | main | **Only engine.** Route-edge based, segment entry times, coverage rules. Added `confidence_status`. Shreya's `intelligence/departure/` (edge-list optimizer, fixture route) **not shipped** — duplicate engine |
| **100-OD benchmark** | `backend/benchmark/od_benchmark.py` + new `charts.py` | main + Shreya | Main's real-routing benchmark with Dijkstra verification is authoritative; Shreya's plotting theme reused for PNG charts + per-pair CSV + `chart_series`. Her synthetic benchmark adapter **not shipped** |
| CPCB data ingestion/cleaning | `backend/intelligence/data_sources/xkdr_cpcb.py` | Shreya | integrated; paths moved to `backend/data/cpcb/` |
| Forecasting (HGB, ridge, RF, persistence, rolling-origin, promotion gates) | `backend/intelligence/forecasting/` | Shreya | integrated unchanged except paths/imports |
| Trained model | `backend/models/mumbai_cpcb_pm25_forecaster.joblib` | Shreya | kept; **scikit-learn pinned to 1.8.0** (artifact fails to load on 1.10 — verified) |
| Data-source strategy + station forecast arbiter | `backend/intelligence/strategy.py` | **new** | ML → persistence → explicit historical replay → unavailable |
| Bedrock advisory + validator + fallback | `backend/intelligence/genai/` + new `advisory_bridge.py` | Shreya + new | advisory now generated inside `/route/compare` from engine facts; validator regex fixed (“departure” noun was flagged as a recommendation) |
| Lambda handlers | `backend/aws/lambdas/{api_handler,collector_handler,normalizer_handler,route_api_handler}.py` | main + new | new Mangum `api_handler` serves the whole API; collector now invokes the normalizer (existing bucket, no S3 notifications) |
| Voice agent | `frontend/src/lib/voiceTools.js`, `voiceToolSpecs.js`, `components/voice/`, `backend/voice_agent.py` | main + new | 3 tools → 17; automatic agent provisioning |
| Frontend shell | `frontend/src/components/global/{Dock,GlobalEffects}.jsx`, `lib/settings.js`, `pages/SettingsPage.jsx` | new | bottom dock replaces top nav (landing + app); global effects; accessibility settings |

## Duplicates found and how they were resolved

| Duplicate | Resolution |
|---|---|
| Two FastAPI apps (`backend.api.app`, Shreya `app.main`) | single app; Shreya's endpoints mapped below |
| Two `GET /forecast/status` meanings (Open-Meteo snapshot vs CPCB model) | Open-Meteo contract kept; CPCB status moved to `GET /forecast/model` and embedded as `ml_forecast` in `/forecast/status` |
| Two departure engines | main kept (segment-level, real routes) |
| Two benchmarks | main kept (real routing, Dijkstra check); Shreya's charts reused |
| Two `.env` loaders/settings | main `backend/config.py` extended with Bedrock + ventilation settings |
| Duplicate evaluation files (`real_cpcb_*` = `cpcb_*` byte-identical) | one copy kept |
| `backend/archive/original_workstreams` (old Tejaswee/Rahul sources) | removed from the final package (superseded, already integrated) |

## Endpoint mapping (Shreya → unified)

| Shreya standalone | Unified API |
|---|---|
| `GET /forecast/status` (CPCB model) | `GET /forecast/model` (+ `ml_forecast` in `GET /forecast/status`) |
| `GET /forecast/stations` | `GET /forecast/stations` (now with observation age/freshness) |
| `POST /forecast/predict` | `POST /forecast/predict` (arbiter; 409 when stale unless `allow_stale_history`) |
| `GET /forecast/report` | `GET /forecast/evaluation` |
| `POST /advisory/generate`, `/advisory/fallback` | same paths; plus `advisory` block inside `POST /route/compare` |
| `POST /departure/evaluate`, `GET /departure/demo` | superseded by `departure_windows` in `POST /route/compare` |
| `POST /benchmark/run`, `GET /benchmark/summary` | `POST /benchmark/run`, `GET /benchmark` (real routing) |
| `GET /transparency` | `GET /transparency` |
| `POST /forecast/evaluate` (synthetic experiment) | not exposed; experiment code kept in `backend/intelligence/forecasting/evaluation.py` and tests |

## Data checked, not assumed

- CPCB extract: 1,014,046 hourly rows, 28 Mumbai stations, **2020-01-01 → 2026-11-08 23:00 IST**. At 2026-12-20 the newest observation is ~42 days old → no live ML forecast; `/forecast/predict` refuses (409) unless an explicitly labelled historical replay is requested.
- The runtime history (`data/cpcb/runtime/station_history_tail.csv.gz`, 194 KB) is rebuilt byte-for-byte from the raw extract by `scripts/build_cpcb_dataset.py` (verified).
- Quick training smoke run in the unified layout completed and promoted HGB (46 s); the shipped model is Shreya's full run (10/10 gates).

## Masterplan items still outside this build

| Item | Status |
|---|---|
| Next.js + TypeScript + Tailwind frontend | not migrated: the working React 19 + Vite app was kept, as instructed |
| AWS deployment, Amplify URL, console screenshots | prepared and validated; needs the team account (see `docs/AWS_DEPLOYMENT.md`) |
| Real Mumbai benchmark numbers | the shipped benchmark is a **fixture** run (labelled); run `scripts/run_benchmark.py` after building the real graph |
| Live ML forecast | blocked by data freshness (extract ends 2026-11-08), by design |
