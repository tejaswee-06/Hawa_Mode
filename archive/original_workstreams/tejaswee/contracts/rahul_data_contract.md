# Contract: Rahul's environmental ingestion → Tejaswee's routing engine

This is the integration contract for the existing DynamoDB table and S3 bucket. Rahul owns collector/normalizer/EventBridge work; Tejaswee owns the route engine and route API.

## DynamoDB table

- Table: `HawaMode-EnvironmentalSnapshots`
- Partition key: `PK` (String)
- Sort key: `SK` (String)
- TTL attribute: `expiresAt` (Number, Unix epoch seconds)

For each configured anchor, write one item per forecast time:

| Attribute | Type | Required | Meaning |
|---|---|---:|---|
| `PK` | String | yes | `CORRIDOR#BANDRA_GOREGAON#ANCHOR#A01` |
| `SK` | String | yes | `FORECAST#2026-12-20T09:00:00+05:30`; timestamp must sort lexically in chronological order within the anchor. |
| `latitude` | Number | yes | Resolved/model-cell latitude returned by provider, not just requested point if provider reports a resolved coordinate. |
| `longitude` | Number | yes | Resolved/model-cell longitude. |
| `pm2_5` | Number | yes | PM2.5 in µg/m³. Never use zero for missing data. |
| `validTime` | String | yes | Forecast valid time in ISO 8601. |
| `retrievedAt` | String | yes | Collector retrieval timestamp in ISO 8601. |
| `source` | String | yes | E.g. `open-meteo-cams-global` (use provider/model name actually returned/documented). |
| `modelResolutionKm` | Number | recommended | Known model grid resolution in km; use 45 for CAMS global only where confirmed. |
| `temporalResolutionHours` | Number | recommended | Provider/model time-step resolution (e.g. 3 for CAMS global). |
| `temporalResolutionHours` | Number | recommended | Known data time-step resolution; e.g. 3 for CAMS global. |
| `qualityFlag` | String | recommended | `valid`, `stale`, `missing`, `fallback`, etc. |
| `expiresAt` | Number | yes for TTL | Unix timestamp seconds; TTL deletion is asynchronous. |

## Query convention used by `backend/api/lambda_handler.py`

The Lambda queries each configured `ANCHOR_IDS` value using:

- `PK = CORRIDOR#{CORRIDOR_ID}#ANCHOR#{anchor_id}`
- `SK begins_with FORECAST#`
- ascending sort order and a bounded near-term forecast window (`Limit=48`)

It selects the common `validTime` nearest to the requested `departure_time` (or current India time if omitted) and ignores records whose `expiresAt` has passed. This avoids mixing forecast hours if ingestion is only partially complete. Store only the near-term forecast window in DynamoDB; keep historical/long-range archives in S3. For the first MVP, the route calculation freezes the selected common snapshot for the entire route; it is not yet a fully time-expanded per-edge forecast. Keep anchor IDs stable and configure `CORRIDOR_ID` and `ANCHOR_IDS` on the Lambda. All anchors must store `validTime` in the same ISO 8601 timezone format (Asia/Kolkata).

## S3 raw and curated outputs

- Raw provider payloads: `raw/open-meteo/`.
- Normalized export/diagnostics: `curated/`.
- Road graph written by the graph notebook: `graph/graph.json`.

Do not put AWS credentials in the JSON payloads or repository. Store the provider-returned/resolved coordinates and units so Tejaswee's IDW code does not treat requested coordinates as roadside observations.
