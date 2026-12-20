# Engineering Audit — HAWA MODE (Rahul Sharma's workstreams)

Date: 2026-12-20. Scope: geospatial graph + AWS data pipeline.

## 1. What was inspected
The only input was `Hawa_Mode_Masterplan.pdf` and the execution brief. **No repository, `requirements.txt`, `package.json`, README, `.env`, AWS config or deployed resources were provided**, so there was nothing existing to reuse, break, or audit line-by-line. The repo was therefore created from scratch following the structure in masterplan §13. If a team repo exists, merge `backend/{ingestion,geospatial,aws,lambdas,exposure}`, `infrastructure/`, `scripts/`, `docs/` into it and keep teammates' folders (`backend/routing`, `backend/api`, `frontend/`) untouched.

## 2. Existing implementation
None found (nothing to inspect).

## 3. Missing implementation (before this work) → status now
| Item | Status |
|---|---|
| OSMnx extraction, edge schema, GraphML/JSON export, validation | Implemented; **run offline on a 5-node fixture only** — Mumbai extraction needs internet (Overpass) |
| Open-Meteo client, schema, validation, retries | Implemented; tested with injected HTTP; **never called against the live API** |
| Collector / Normalizer Lambdas, S3, DynamoDB TTL, EventBridge, IAM, CloudWatch | Implemented; tested with moto; template passes `cfn-lint`; **not deployed** |
| Exposure data integration | Implemented + unit tested |

## 4. Broken implementation / integration problems
None existing. Spec ambiguities found and the decision taken:
1. **Model resolution is not in the Open-Meteo response.** `model_domain=cams_global` and ~45 km / 3-hourly are stored as documented constants with a `provenance` note, not as measured metadata.
2. **Anchors are not independent.** At ~45 km all five anchors very likely resolve to one cell → PM2.5_base ≈ identical everywhere; route differences then come *only* from road multipliers. Every record carries `low-spatial-resolution`, every edge carries `low_spatial_resolution`.
3. **Speed precedence.** Masterplan allows OSM `maxspeed` or a controlled mapping. Decision: controlled class mapping only (30/24/20/16 km/h); `maxspeed` is preserved but unused. Time is "modelled free-flow", not live traffic.
4. **Unknown road classes** (`service`, `unclassified`, …) → fallback multiplier 1.40 / 16 km/h and flag `road_class_fallback` (never favourable). `motorway*` is grouped with trunk/primary (assumption).
5. **Edge-list highway tags** from OSMnx simplification resolve conservatively (highest multiplier) with `mixed_highway_tags`.
6. **Dependencies:** masterplan mentions Python `requests`; the Lambdas use stdlib `urllib` so the bundle has zero third-party packages (boto3 is in the runtime).
7. **S3 → Lambda trigger** keyed on a per-run `manifest.json` (written last) so the normalizer never races between the air-quality and weather objects. No SQS needed.
8. **Idempotency:** raw key = provider + UTC hour; a duplicate invocation skips it (metric `DuplicateIngestionSkipped`). `force=true` overrides.

## 5. Security risks (and mitigations in code)
- Credentials: none in code; `.env` git-ignored; `.env.example` has no secrets; Open-Meteo needs no key.
- IAM: one role per Lambda; S3 limited to `raw/*` (collector) and `raw/*` read + `curated/*` write (normalizer); DynamoDB `PutItem/BatchWriteItem` on the one table; `PutMetricData` restricted by namespace condition; scheduler role can invoke only the collector.
- S3: public access blocked, SSE-AES256, bucket `DeletionPolicy: Retain`.
- Input validation: every provider response is structure-, unit-, timezone- and range-checked before storage; malformed data is rejected, not repaired.
- Residual: `cloudwatch:PutMetricData` cannot be resource-scoped (namespace condition is the tightest available). Collector can read `raw/*` (needed for the duplicate `HeadObject`).

## 6. Deployment readiness
Code + template ready; **blocked on AWS credentials** (SAM deploy, EventBridge enable, live smoke test) and **internet** (graph extraction, first live Open-Meteo call).

## 7. Prioritized plan (remaining)
1. Run `make graph` → commit graph → hand `graph_version` to Tejaswee.
2. `./scripts/deploy.sh` → `python scripts/smoke_live.py` → screenshots.
3. First live run: confirm Open-Meteo parameters (`domains=cams_global`), unit string `μg/m³`, and that multi-coordinate requests return a JSON list (see AWS_DEPLOYMENT.md §Troubleshooting).
4. Sensitivity test of multipliers (with Tejaswee/Shreya).

---
# Second-pass audit (re-inspection of the delivered code; did not trust the first report)
Environment: no outbound access to Open-Meteo / Overpass / AWS endpoints, no AWS credentials, no AWS/SAM CLI preinstalled, no Docker.

## Findings fixed
| # | Finding | Fix | Evidence |
|---|---|---|---|
| 1 | **Real bug:** a partial ingestion (one provider failed) returned normally from the collector Lambda, so Lambda/Scheduler retries never ran and that hour stayed incomplete. | Handler raises `PartialCollection`; retry skips the existing raw object (idempotent) and fetches only the missing provider, then rewrites the manifest. | `test_collector_handler_raises_on_partial_and_retry_fetches_only_missing` |
| 2 | JSON export would crash on numpy ints from real OSMnx graphs (`int64` not serializable) — not exercised by the 5-node fixture. | `_json_default` converts numpy int/float/bool (NaN→null). | `test_json_export_handles_numpy_types` |
| 3 | bandit B101 `assert` in production retry code. | Explicit raise. | bandit: no findings |
| 4 | Routing contract was only documented, not exercised. | Consumer test builds A* from `graph.json` + `routing_bounds` only and checks A*==Dijkstra, no heuristic overestimate. | `test_routing_contract.py` (fixture graph) |

## Corrections to the first report
- "COMPLETE (mock-verified)" items are complete **only against moto**. Nothing was ever verified on real AWS.
- The five fixture anchors resolving to distinct cells in `verify_providers` dry-run is an artifact of synthetic data; real behaviour is still unknown until the live run.

## Still unverified (blocked, not failed)
Live Open-Meteo parameters, real Mumbai graph, CloudFormation deploy, IAM behaviour, EventBridge firing, TTL enablement, CloudWatch alarms, live smoke test. See `docs/FINAL_ENGINEERING_REPORT.md`.
