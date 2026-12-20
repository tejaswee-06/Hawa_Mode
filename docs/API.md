# Hawa Mode API (unified)

Local base URL: `http://127.0.0.1:8000/api` (website + API) or `http://127.0.0.1:8000` with `backend.api.app:app` (API only). AWS: the `ApiUrl` stack output. Interactive schema: `/docs`; machine-readable: `/openapi.json`. Typed models: `backend/backend/contracts/api_models.py`. The detailed field contract of `/route/compare` is in `backend/docs/API_CONTRACT.md`; sample responses in `backend/docs/samples/` (fixture).

Errors always look like `{"error": "...", "how_to_fix": "...", "detail": ...}` (FastAPI validation errors use `detail: [...]`).

## Routing

| Method & path | Purpose |
|---|---|
| `POST /route/compare` | fastest vs lowest-exposure routes, comparison, six departure windows, coverage, sources, warnings, assumptions, **`advisory`**, **`forecast_source`** |
| `GET /locations` | named corridor localities that snap onto the loaded graph (+ spoken aliases) |
| `GET /graph/status` | graph version, size, bbox, fixture flag |

Request:

```json
{"origin": {"name": "Bandra"}, "destination": {"lat": 19.165, "lon": 72.845},
 "departure_time": "2026-12-20T18:00:00+05:30", "mode": "drive",
 "include_departure_windows": true, "include_segments": true, "include_advisory": true, "language": "en"}
```

New in v2: names accept aliases (“bandra” → Bandra West); localities Khar West, Santacruz West, Vile Parle West, Juhu, Andheri West, Jogeshwari West; segments include `positions` ([lat, lon]) and `road_name`; routes include `estimated_inhaled_mass_ug`; `departure_windows.confidence_status`; `advisory` = `{explanation, source: bedrock|deterministic_fallback, language, fallback_reason, validation, facts, grounding}`.

## Environmental data and forecasting

| Method & path | Purpose |
|---|---|
| `GET /forecast/status` | Open-Meteo snapshot: latest retrieval, age, horizon, anchors, missing/stale counts, resolution, flags, ingestion runs, **`ml_forecast`**, **`data_source_strategy`** |
| `GET /forecast/series?hours_back=&hours_ahead=` | hourly corridor PM2.5 + weather (model estimate) |
| `POST /ingest/run` | fetch Open-Meteo now (fixture mode: refresh synthetic snapshot) |
| `GET /forecast/model` | CPCB model status, live/stale decision and reasons, strategy |
| `GET /forecast/stations` | CPCB stations with last observation time, age, freshness |
| `POST /forecast/predict` | `{station_id, history?, allow_stale_history?}` → ML / persistence / labelled replay; **409** when stale and not allowed |
| `GET /forecast/evaluation` | chronological backtest by horizon + promotion gates (historical) |

## Benchmark

| Method & path | Purpose |
|---|---|
| `GET /benchmark?include_pairs=false` | latest 100-OD run for the data mode: summary, Dijkstra verification, `chart_series`, output paths |
| `POST /benchmark/run?pairs=100&seed=42` | run it on the loaded graph + snapshot; writes JSON, CSV and PNG charts |

## Advisory, voice, meta

| Method & path | Purpose |
|---|---|
| `GET /advisory/status` | Bedrock enabled/model configured (no credentials) |
| `POST /advisory/generate` | `{facts, language, use_bedrock}` → validated explanation or fallback; 422 on inconsistent facts |
| `POST /advisory/fallback` | deterministic template only |
| `GET /voice/status` | key/agent set? agent provisioned? |
| `GET /voice/signed-url` | short-lived ElevenLabs signed URL (key stays server-side) |
| `GET /voice/agent-config` | tools + first message configured on the agent |
| `POST /voice/provision?force=` | configure the agent now (local requests only) |
| `POST /feedback` | contact form → `backend/data/feedback/feedback.jsonl` |
| `GET /health`, `GET /`, `GET /transparency` | status, endpoint list, sources/assumptions/limitations |
