# Hawa Mode architecture

## One application, two runtimes

```text
                       ┌──────────────── Browser (React 19 + Vite) ────────────────┐
                       │ Landing · Planner · Routes · Departure · Insights · ...   │
                       │ Bottom Dock · PixelSnow/SwarmCursor layer · Settings       │
                       │ Hawa Assistant ──(17 client tools)──► same app state/API   │
                       └───────────┬───────────────────────────────┬───────────────┘
                                   │ /api (JSON)                   │ signed URL (WebSocket)
                                   ▼                               ▼
   Local:  uvicorn backend.api.site:app  (website + API on :8000)      ElevenLabs Agents
   AWS:    API Gateway HTTP API ─► hawamode-api Lambda (Mangum ─► the same FastAPI app)

   FastAPI app (backend/api/app.py)
     ├─ /route/compare ─► HawaService.compare
     │     graph (OSMnx drive graph, directed) ─► EnvironmentField (Open-Meteo CAMS snapshot, IDW + time interp.)
     │     ─► fastest A* (h = haversine / v_max) and lowest-exposure A* (h = C_min·haversine / v_max)
     │     ─► time-dependent evaluation at edge entry times ─► comparison (10 % uncertainty band)
     │     ─► departure engine (6 hourly candidates, frozen-snapshot A* each) ─► advisory (Bedrock | template)
     ├─ /forecast/status, /forecast/series ─► snapshot store (SQLite locally | DynamoDB on AWS)
     ├─ /forecast/model, /stations, /predict, /evaluation ─► intelligence/strategy.py (CPCB model arbiter)
     ├─ /benchmark ─► reports/benchmark (local) | s3://…/benchmarks/ (AWS)
     ├─ /advisory/* , /transparency
     └─ /voice/status, /voice/signed-url, /voice/agent-config, /voice/provision

   Scheduled data path (AWS): EventBridge Scheduler (hourly) ─► hawamode-collector ─► S3 raw/ + manifest
       ─► (async invoke) hawamode-normalizer ─► DynamoDB hawamode-env-snapshots (TTL) + S3 curated/ ─► CloudWatch
   Locally the same collector/normalizer run in a background thread every 60 min.
```

## Data-source strategy (single place: `backend/intelligence/strategy.py`)

1. **Road edges** get PM2.5 only from the Open-Meteo CAMS forecast. No valid forecast at the departure → the lowest-exposure route is `unavailable`, the fastest (travel-time) route is still returned. Missing values are never zero: a conservative fallback is flagged and excluded from coverage.
2. **CPCB history** trains and evaluates the station model. It is never shown as current air quality and never attached to edges (stations and the 45 km CAMS grid are different spatial supports).
3. **Station forecast**: HGB model if promoted **and** the station's latest observation is ≤ 6 h old → otherwise persistence (if fresh) → otherwise `unavailable_stale` (HTTP 409). A historical replay is returned only when explicitly requested and is labelled `HISTORICAL REPLAY`.
4. **Advisory**: Bedrock only if enabled; the validator rejects any number not in the facts, medical/guarantee words and unsupported recommendations → deterministic template.
5. Every response names its source, timestamp, coverage and caveats.

## Exposure quantities (never mixed)

| Quantity | Unit | Where |
|---|---|---|
| PM2.5 concentration | µg/m³ | `mean_pm25_ug_m3`, segment `pm25_edge_ug_m3` |
| Concentration-time exposure index `E = Σ C_e·t_e` | µg·h/m³ | primary metric, Green A* objective |
| Estimated inhaled mass `E × V` (V = 0.0125 m³/min) | µg | display only (`estimated_inhaled_mass_ug`); a constant V never changes the ranking |

## Departure engine (only one)

`backend/departure/scoring.py`: for k = 0…5 h, freeze the snapshot at t₀+k, run the lowest-exposure A*, evaluate that route and the fastest route at each edge's estimated entry time, require ≥ 80 % valid coverage, rank only covered candidates, compare with leaving now, and call a window better only if the gain exceeds the 10 % band. `confidence_status` ∈ {supported, current_departure_is_lowest, no_meaningful_difference, insufficient_coverage}.

## Frontend structure

- `main.jsx`: one `BrowserRouter` with the global `GlobalEffects` layer and `Dock`, the landing page at `/` and the lazily loaded app shell (`AppRoot`) under `/app/*`.
- `lib/journey.jsx`: the single source of truth for the journey, the latest result, the selected route and the PM overlay — used by the forms **and** the voice tools.
- `lib/settings.js`: accessibility store applied to `<html>` (`data-contrast`, `data-motion`, `--text-scale`, `data-links`).
- Effects: one PixelSnow + one SwarmCursor instance, fixed behind content (`z-index 0`, `pointer-events: none`), off with reduced motion, without WebGL2, or via Settings; the swarm only with a fine pointer.

## Accessibility

Keyboard-operable dock (←/→), skip link, visible focus rings, semantic headings, labelled icon buttons, `role=switch` toggles, live status announcements, text table under the map, text summaries for charts, non-colour route cues (dashed fastest / solid green + labels), high-contrast mode, text size, reduced motion. axe-core (WCAG 2.0/2.1 A + AA) reports **0 violations** on all nine pages.
