# Hawa Mode API contract (backend → Sohana's Next.js frontend)

The base URL locally is `http://127.0.0.1:8000`. The interactive schema is at `/docs`, and the machine-readable one at `/openapi.json`.
The typed models are in `backend/contracts/api_models.py`. This contract supersedes `contracts/sohana_api_contract.md` from Tejaswee's ZIP. The fields are kept, the exposure unit is now **µg·h/m³**, and new blocks were added.

CORS: `HAWA_CORS_ORIGINS` (default `*`). For the Next.js dev server, set `http://localhost:3000`.

## POST `/route/compare`

### Request
```json
{
  "origin": {"name": "Bandra West"},
  "destination": {"lat": 19.1650, "lon": 72.8450},
  "departure_time": "2026-12-20T09:00:00+05:30",
  "mode": "drive",
  "include_departure_windows": true,
  "include_segments": false
}
```
- `origin` / `destination`: `{name}` (currently `Bandra West`, `Goregaon West`; see `GET /locations`) or `{lat, lon}`. Points further than `HAWA_MAX_SNAP_M` (1000 m) from the drive graph are rejected with 422.
- `departure_time`: ISO-8601. A naive time is read as Asia/Kolkata. Omit it for "now".
- `mode`: only `"drive"`.

### Response (main fields)
| Field | Meaning |
|---|---|
| `status` | `ok`, or `partial` (lowest-exposure route unavailable, e.g. no forecast for that time) |
| `data_mode`, `data_mode_warning` | `live` or `fixture`. **In fixture mode, show the warning prominently.** |
| `request.origin/destination` | resolved coordinates, `snapped_node`, `snap_distance_m` |
| `request.departure` | `{utc, local}` |
| `fastest_route` / `cleanest_route` | see the route object below. `cleanest_route` can be `null`. |
| `comparison` | `verdict`, `recommended_route` (`fastest`/`cleanest`), `message`, exposure difference and %, extra time (s/min/%), detour (m/%), `same_route`, `tolerance_relative` |
| `departure_windows` | six candidates, `status`, `recommendation` (see below) |
| `data_coverage` | fraction of route time/length with valid PM2.5 (not fallback), plus record counts |
| `source_metadata` | `environment` (sources, retrieval times, horizon, resolution, distinct model cells), `graph` (version, attribution, fixture flag), `road_model` (multipliers/speeds), `attribution` |
| `quality_warnings` | list of strings. **Show them.** |
| `assumptions` | list of strings (for an "About this estimate" panel) |
| `engine` | runtime, tolerance, units |

**Route object**
| Field | Meaning |
|---|---|
| `geometry` | GeoJSON LineString, coordinates `[lon, lat]` |
| `leaflet_positions` | `[[lat, lon], ...]` for React-Leaflet `<Polyline positions=...>` |
| `distance_m`, `distance_km`, `duration_s`, `duration_min` | modelled free-flow values (not live traffic) |
| `exposure_index_ug_h_m3` | **headline exposure**: time-dependent concentration-time index (µg·h/m³). `null` if unavailable |
| `exposure_frozen_snapshot_ug_h_m3` | the value the Green A* minimised (departure-time snapshot) |
| `mean_pm25_ug_m3` | time-weighted mean modelled PM2.5 along the route |
| `coverage_time_fraction`, `coverage_length_fraction` | 0–1 |
| `exposure_status` | `complete` / `partial` (some fallback edges) / `unavailable` |
| `fallback_edges`, `road_class_fallback_edges`, `road_class_mix_m` | data-quality details |
| `arrival_time_utc` | departure + modelled duration |
| `search` | A* diagnostics: heuristic, explored_nodes, queue_pops, queue_pushes, runtime_ms, path_cost |
| `segments` | only when `include_segments=true`: per edge entry time, PM2.5, flag, road class |

**`comparison.verdict`**
- `lower_exposure_route_found`: Green is lower by more than the tolerance (default 10 %). `recommended_route = "cleanest"`.
- `no_meaningful_difference`: the difference is within the tolerance. **Do not present Green as a winner.**
- `same_route`: Red and Green are the same path.
- `cleanest_not_lower_when_time_dependent`: Green was optimal on the snapshot but not after time-dependent evaluation. Treat the routes as equivalent.
- `cleanest_unavailable`: no PM2.5 data for that departure time.

**`departure_windows`**
- `candidates[]`: `offset_hours` 0–5, `departure {utc, local}`, `status` (`ok` / `partial` / `unavailable`), `cleanest_exposure_ug_h_m3`, `fastest_exposure_ug_h_m3`, durations, `coverage_time_fraction`, `arrival`.
- `recommendation`: `best_departure`, `improvement_vs_now_percent`, `meaningful`, `message`. The wording is always "lowest modelled exposure among evaluated windows", never "clean air".

### Errors
`{"error": "...", "how_to_fix": "...", "detail": ...}`

| Code | When |
|---|---|
| 400 | unknown name, bad departure_time, unsupported mode |
| 422 | validation error (pydantic), point outside the corridor, no route |
| 503 | road graph not generated yet, with `how_to_fix` |

## GET `/forecast/status`
`status` (`ok` / `stale` / `no_data`), `latest_retrieved_at`, `data_age_hours`, `forecast_horizon {start_utc, end_utc, hours}`, `anchor_count`, `anchors[]`, `distinct_model_cells`, `missing_records`, `stale_records`, `valid_records_used`, `sources`, `resolution`, `flags` (always `low-spatial-resolution`), `last_ingestion_runs[]`, `storage`.

## GET `/benchmark`
The cached 100-OD summary (`config`, `summary`, `failures`, `is_fixture`, `warning`). It returns 404 until `POST /benchmark/run` (or `scripts/run_benchmark.py`) has been run. Add `?include_pairs=true` for per-pair rows.

## Display rules (masterplan sections 9 and 17)
- Red = `fastest_route`, Green = `cleanest_route`.
- Call the numbers *estimated* / *modelled*. Never call them "dose", "health risk" or "clean air".
- Show the source timestamp (`source_metadata.environment.retrieved_at_max`), the coverage, the resolution caveat and the OSM attribution.
- If the request fails, show a recoverable error. Do not keep showing stale numbers as if they were fresh.

## Endpoints added for the website (backend/api/extras.py)

When the whole website runs from `START_HAWA_MODE.bat`, the API is mounted under `/api` (for example `GET /api/health`) and the built website is served at `/` by `backend.api.site:app`. `backend.api.app:app` still serves the API at the root, unchanged.

### GET `/forecast/series?hours_back=6&hours_ahead=24`
Hourly corridor PM2.5 from the stored snapshot: `points[]` with `valid_time_utc`, `valid_time_local`, `is_past`, `mean_pm25_ug_m3`, `min_pm25_ug_m3`, `max_pm25_ug_m3`, `anchors_valid`, plus weather means when present. Also `unit` (µg/m³), `data_mode`, `is_synthetic`, `sources`, `retrieved_at_max`, `resolution` and `note`. Only `valid` records are used. This is the regional model, not a street measurement.

### GET `/voice/status`
`{configured, api_key_set, agent_id_set, provider, how_to_fix}`. It never returns the key.

### GET `/voice/signed-url`
The server calls ElevenLabs `GET /v1/convai/conversation/get-signed-url?agent_id=…` with the `xi-api-key` header and returns `{signed_url, connection_type: "websocket"}`. The browser passes it to `Conversation.startSession({ signedUrl })` from `@elevenlabs/client`.
- 503: not configured
- 502: ElevenLabs unreachable, key rejected, or agent not found (with `how_to_fix`)

`ELEVENLABS_API_KEY` and `ELEVENLABS_AGENT_ID` are read from `backend/.env` on every call. A non-empty environment variable wins over the file.

### POST `/feedback`
Request: `{kind: general|issue|feature|feedback, name, email, message (10–4000 chars), page?, rating? 1–5}`.
Returns 201 `{status: "saved", id, stored_in}`. Each message is added as one line to `data/feedback/feedback.jsonl`. No email is sent.
