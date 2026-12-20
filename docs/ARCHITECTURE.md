# Architecture (local-first; AWS later)

```
                    +--------------------- scheduled data path ---------------------+
 Open-Meteo AQ  --> | Collector  --> raw store --> Normalizer --> curated store       |
 Open-Meteo Wx  --> | (retries,     (data/raw     (canonical     (data/curated JSONL) |
                    |  validation)   or S3 raw/)   record)    --> snapshot store       |
                    |                                            (SQLite or DynamoDB)  |
                    +--------------------------------------------------+-------------+
                                                                       |
 OSM (Overpass) --> extract_graph (OSMnx) --> data/graph/graph.json    |
                                                     |                 v
                    +----------------------- route path ------------------------------+
 POST /route/compare| HawaService: snap -> EnvironmentField(IDW x time) -> edge PM2.5    |
                    |  -> fastest A* (haversine/v_max) -> cleanest A* (C_min heuristic)  |
                    |  -> time-dependent evaluation -> six-hour departure scoring        |
                    |  -> comparison + coverage + warnings + assumptions -> JSON         |
                    +--------------------------------------------------------------------+
```

| Masterplan component | Local implementation | AWS implementation (kept for later) |
|---|---|---|
| EventBridge Scheduler | background thread in the API (`HAWA_INGEST_INTERVAL_MIN`) + `scripts/run_ingestion.py` | `HourlyIngestion` schedule in `infrastructure/template.yaml` |
| Collector Lambda | `backend/ingestion/collector.py` via `pipeline.run_ingestion` | `backend/aws/lambdas/collector_handler.py` |
| S3 raw / curated | `LocalObjectStore` under `data/` (same keys) | `S3Store` |
| Normalizer Lambda | `backend/ingestion/normalizer.py` (called directly) | `normalizer_handler.py` (S3 manifest trigger) |
| DynamoDB hot snapshot + TTL | `SQLiteSnapshotStore` (`expires_at`, checked on read) | `DynamoStore` (`expiresAt` TTL, checked on read) |
| CloudWatch metrics | `LocalMetrics` counters stored in each ingestion run | `MetricsEmitter` + alarms/dashboard |
| API Gateway + route Lambda | FastAPI + uvicorn (`backend/api/app.py`) | HTTP API + `route_api_handler.py` |
| Bedrock advisory | not in Tejaswee/Rahul scope (Shreya); `comparison.message` gives a deterministic fallback text | — |

Storage is selected with `HAWA_STORAGE_BACKEND=local|aws` (`backend/storage/factory.py`).

## Key algorithms
- **Edge PM2.5:** IDW (p=2) over the valid anchors at each forecast hour, evaluated at the along-polyline edge midpoint. Linear interpolation between hours (gaps > 3 h are not interpolated). Then × road multiplier.
- **Fastest:** `w = length / speed` [s]. Heuristic `h = haversine(u, goal) / v_max × s`, where `s = min(1, min_e length_e / straight_e)` is the admissibility guard (≈1 on OSM data).
- **Cleanest:** `w = C_e × t_e / 3600` [µg·h/m³]. Heuristic `h = C_min × haversine / v_max / 3600 × s`. When C_min ≤ 0, a zero heuristic is used.
- **A\* implementation:** lazy-deletion binary heap, stale-entry skip, reopening allowed. Parallel edges are relaxed individually. Logs explored nodes, queue pops/pushes, runtime, cost, distance, time.
- **Departure scoring:** for k = 0..5 h, freeze the snapshot at t_k, run the cleanest A*, then evaluate PM2.5 at each edge's entry time. Candidates not fully covered are `partial` or `unavailable`.
