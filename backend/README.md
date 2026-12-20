# Hawa Mode — unified backend (Tejaswee + Rahul + Shreya workstreams)

> This is the backend half of the single Hawa Mode project. Start with the root `README.md`
> (one-click Windows launcher, voice set-up) and `docs/` (architecture, API, AWS deployment,
> integration map). Shreya's CPCB forecasting, data-source strategy and Bedrock advisory now live in
> `backend/intelligence/` and are served by this same FastAPI app.

Pollution-aware route and departure planning for the pilot corridor **Bandra West → Goregaon West, Mumbai**.

The backend compares the **fastest** route (Red) with the route of **lowest estimated PM2.5 concentration-time exposure** (Green). It also scores the **next six hourly departure times**. Everything runs **locally on Windows, with no AWS account**.

> Hawa Mode **estimates** route exposure. It does not measure the air on every street, it is not a dose, and it gives no medical advice. PM2.5 comes from the Open-Meteo/CAMS global model (~45 km grid), with declared road-class multipliers.

---

## 1. Quick start (Windows)

1. Install **64-bit Python 3.12** from <https://www.python.org/downloads/windows/>. Tick **"Add python.exe to PATH"** during installation. Python 3.13 and 3.14 also work.
2. **Extract** `Hawa_Mode_Integrated_Backend.zip` (right-click → Extract All).
3. Double-click **`RUN_HAWA_MODE.bat`**.

The launcher then:
- finds Python and checks its version, then creates `.venv` and installs the pinned packages (first run: 3–10 min, needs internet);
- creates the local folders, `.env` and the SQLite store;
- checks for the **real Mumbai road graph**. If it is missing, it offers to build it from OpenStreetMap (1–5 min, needs internet) or to start the clearly-labelled **fixture demo**;
- starts the API:
  - API: **http://127.0.0.1:8000**
  - Swagger: **http://127.0.0.1:8000/docs**
- keeps the window open and shows a clear error message if any step fails.

To start the synthetic demo directly: `RUN_HAWA_MODE.bat fixture`.

To run every test with a PASS/FAIL summary, double-click **`TEST_HAWA_MODE.bat`**. It can also run the live Open-Meteo tests if you have internet.

### What happens in live mode
- At startup, and then every 60 minutes, the server calls Open-Meteo:
  - Air Quality API: PM2.5
  - Weather API: temperature, humidity, wind and pressure
- It stores the raw responses in `data/raw/`, normalised records in `data/curated/`, and the latest snapshot in `data/hawa_snapshots.sqlite3`.
- Without internet the fastest route still works. The lowest-exposure route is then reported as **unavailable**, never as a fake value.

## 2. API

| Endpoint | What it does |
|---|---|
| `POST /route/compare` | Fastest vs lowest-exposure route, geometry, distance, duration, exposure, comparison, six-hour departure windows, coverage, sources, warnings, assumptions |
| `GET /forecast/status` | Latest snapshot time, forecast horizon, anchors, missing/stale counts, resolution, last ingestion runs |
| `GET /benchmark` | Latest 100-OD benchmark (run it with `POST /benchmark/run`) |
| `POST /ingest/run` | Fetch Open-Meteo now |
| `GET /graph/status`, `GET /locations`, `GET /health` | Diagnostics |

Example request:
```json
{"origin": {"name": "Bandra West"}, "destination": {"name": "Goregaon West"},
 "departure_time": "2026-12-20T09:00:00+05:30", "mode": "drive"}
```
`origin` and `destination` can also be `{"lat": 19.06, "lon": 72.83}`. The full contract for the frontend is in **`docs/API_CONTRACT.md`**. Sample responses are in `docs/samples/` (generated in fixture mode and labelled as such).

## 3. How it works (one line)

Open-Meteo → Collector → raw store → Normalizer → curated store → latest snapshot (SQLite) → graph loader → exposure → fastest A* → lowest-exposure A* → unified API response.

- **Graph:** OSMnx `network_type="drive"`, directed, one-way restrictions preserved, largest strongly connected component, stable `edge_id = u-v-key`.
- **Exposure:** `PM2.5_edge = PM2.5_base × road_multiplier` and `E = Σ C_e × t_e` (t in hours), unit **µg·h/m³**.
- **Fastest A\*:** heuristic `haversine / v_max`.
- **Lowest-exposure A\*:** heuristic `C_min × haversine / v_max`. It falls back to a zero heuristic when C_min is 0 or unknown. Both are checked against Dijkstra.
- **Search vs evaluation:** each A* run uses one frozen departure snapshot (costs never change mid-search). The reported exposure is time-dependent: PM2.5 is looked up at each edge's estimated entry time.
- **Missing data:** never zero. A conservative fallback is used, flagged, and excluded from coverage.

Details: `docs/ARCHITECTURE.md` and `docs/DATA_CONTRACTS.md`.

## 4. Useful commands (inside the activated `.venv`)

```bat
python -m backend.geospatial.extract_graph --out-dir data\graph   :: real Mumbai graph (internet)
python scripts\run_ingestion.py                                   :: one live Open-Meteo ingestion
python scripts\verify_providers.py                                :: check the live Open-Meteo response format
python scripts\run_benchmark.py --pairs 100 --seed 42             :: 100-OD benchmark -> reports\benchmark\
python scripts\run_ml_evaluation.py --fetch-history               :: ML experiment on 92 days of history (internet)
python -m pytest tests                                            :: offline test suite
python -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
```

## 5. Project layout

```
backend/
  api/            FastAPI app + HawaService (the one integration point)
  routing/        A* / Dijkstra (instrumented), route comparison
  geospatial/     OSMnx extraction, export, validation, road model, unified graph loader
  exposure/       time-aware PM2.5 field (IDW + time interpolation), exposure maths
  ingestion/      Open-Meteo client, validators, collector, normalizer, pipeline
  departure/      six-hour departure scoring
  forecasting/    ML evaluation (persistence / Ridge / RF / GBR)
  benchmark/      100-OD benchmark
  contracts/      canonical schemas + typed API models
  storage/        ObjectStore / SnapshotStore interfaces, local filesystem, SQLite
  aws/            S3, DynamoDB, CloudWatch adapters + Lambda handlers (API via Mangum, collector, normalizer)
  intelligence/   CPCB forecasting, data-source strategy, Bedrock advisory (Shreya)
data/  config/road_model.json, graph/ (real graph is generated here), fixtures/ (labelled test data)
infrastructure/   SAM template (ingestion + API, existing bucket, hawamode-*) and IAM notes
scripts/          setup, checks, ingestion, benchmark, ML, fixtures, packaging
tests/            unit, integration, benchmarks, live (opt-in)
reports/          benchmark, CPCB model evaluation, data quality, figures; history/ = earlier integration reports
models/           trained CPCB forecaster (scikit-learn 1.8.0)
```

## 6. AWS

Nothing in the local server calls AWS. The validated SAM template, Lambda bundles (`scripts/package_lambda.sh all`) and the step-by-step CloudShell guide are ready: see `../docs/AWS_DEPLOYMENT.md`. The backend switches storage with `HAWA_STORAGE_BACKEND=aws`.

## 7. Data sources and attribution

- Map data © OpenStreetMap contributors, ODbL 1.0 — <https://www.openstreetmap.org/copyright>
- Air quality: Open-Meteo Air Quality API (CAMS) — <https://open-meteo.com/en/docs/air-quality-api>
- Weather: Open-Meteo Weather Forecast API — <https://open-meteo.com/en/docs>
- CPCB CAAQM station data via the XKDR India Air Quality Database (CC BY 4.0) — <https://airquality.xkdr.org/>

## 8. Team

| Person | Workstream |
|---|---|
| Tejaswee Rajput | Routing engine, A*, exposure, API, integration |
| Rahul Sharma | OSM graph extraction, Open-Meteo ingestion, AWS data pipeline |
| Sohana Pilli | Frontend (consumes `docs/API_CONTRACT.md`) |
| Shreya Dubey | CPCB forecasting, data-source strategy, benchmark analysis, Bedrock advisory (`backend/intelligence/`) |

Reports: `../reports/FINAL_TEST_REPORT.md` (this release); earlier integration reports in `reports/history/`.
