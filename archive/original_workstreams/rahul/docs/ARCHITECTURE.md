# Architecture — scheduled data path (Rahul)

```
EventBridge Scheduler (rate(1 hour))
   └─► Collector Lambda ──► Open-Meteo Air Quality + Weather (2 calls, all 5 anchors per call, tz=Asia/Kolkata)
          └─► S3 raw/air_quality/dt=…/hour=…/air_quality.json   (immutable, one per UTC hour)
              S3 raw/weather/…/weather.json
              S3 raw/manifests/…/manifest.json   ──(S3 ObjectCreated, prefix raw/manifests/)──┐
                                                                                             ▼
                                                                                   Normalizer Lambda
                                                      ┌───────────────────────────────┴───────────────┐
                                                      ▼                                               ▼
                                   DynamoDB hot cache (PK anchor, SK forecast time, TTL expiresAt)   S3 curated/…/snapshot.jsonl + curated/latest.json
CloudWatch: custom metrics (HawaMode/Ingestion), Lambda metrics/logs (JSON), 8 alarms, dashboard
```
Graph path (offline, run by Rahul): `python -m backend.geospatial.extract_graph` → `data/graph/{graph.graphml,graph.json,graph_meta.json}` (optionally `--upload-s3` → `graphs/<graph_version>/`).

## Key design decisions
- **Two Lambdas, no queue.** The manifest-triggered S3 event is enough buffering; failures retry once (Lambda async) and are idempotent.
- **Batch coordinates:** 2 API calls/hour (not 10) → lower rate-limit exposure; raw object preserves the untouched provider array.
- **Backoff:** `min(max_delay, base·2^n) + jitter`, honours `Retry-After` (capped), retries only timeout/connection/429/5xx; 4xx fails fast; malformed JSON is not retried.
- **Partial failure:** air-quality OK + weather failed → normalizer still writes PM2.5 with `weather_missing:*` flags; total failure raises (alarm + Scheduler retry).
- **Missing ≠ 0:** null/negative/NaN/implausible PM2.5 → `pm2_5_ug_m3: null` + `quality_flag` (`missing`/`invalid`); stored as DynamoDB NULL.
- **TTL is lazy:** `expiresAt = retrieved_at + HAWA_HOT_TTL_HOURS`; readers MUST use `DynamoStore.get_record/query_window` (or `is_expired`) which reject expired-but-present items.
- **Exposure:** `PM2.5_edge = base × multiplier`; `E = Σ C·t [µg·h/m³]`; optional `Σ C·V·t_min [µg]` only with a configured ventilation. Never called "dose"/"risk".
