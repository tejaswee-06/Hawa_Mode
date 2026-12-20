# Final engineering report — HAWA MODE (Rahul's workstreams) — updated 2026-12-20 (second pass)

Legend: **VERIFIED-LOCAL** = executed here with real code, real libraries; **MOCKED** = moto; **LIVE** = real AWS/provider (none yet).

## Task status (P0 / P1 / P2)
| # | Task | Status | Evidence / exact blocker |
|---|---|---|---|
| 1 | Install & verify deps | DONE (VERIFIED-LOCAL) | `pip install -r requirements-dev.txt`; `pip-audit`: no known vulns |
| 2 | Full test suite | DONE | 61 passed, 2 skipped (live, opt-in) |
| 3 | Fix failures | DONE | none failing; 1 real bug + 2 hardening fixes found by audit (see audit §second pass) |
| 4 | Verify Open-Meteo params live | **BLOCKED** | sandbox has no route to `*.open-meteo.com` (curl code 000). Run `python scripts/verify_providers.py` |
| 5-7 | Extract / export / validate real Mumbai graph | **BLOCKED** | no route to Overpass (curl 000 on overpass-api.de and kumi mirror). `data/graph/` intentionally holds NO graph; synthetic fixture NOT substituted. Run `python -m backend.geospatial.extract_graph --out-dir data/graph` |
| 8 | Validate SAM/CFN | DONE | `cfn-lint` clean; `sam validate --lint` valid |
| 9 | Deployment package | DONE | `./scripts/package_lambda.sh` (80 KB, stdlib+boto3 only); `sam build` built both functions |
| 10-14 | Deploy, verify S3/Lambda/DDB/TTL/EventBridge/CloudWatch, smoke, live tests, raw→curated | **BLOCKED** | no AWS credentials in sandbox (no env vars, no ~/.aws); STS endpoint unreachable. Run `./scripts/run_remaining.sh` |
| 14b | raw→curated ingestion logic | DONE (MOCKED) | `test_normalizer_process_manifest_end_to_end` |
| 15 | Routing contract verified | DONE (VERIFIED-LOCAL, fixture graph) | `test_routing_contract.py` |
| 16 | Handoff evidence | DONE | `docs/HANDOFF_EVIDENCE.md` |
| 17 | Audit + report updated | DONE | this file + audit |
| 18 | Hackathon evidence checklist | DONE | `docs/AWS_EVIDENCE_CHECKLIST.md` |

## Workstream scorecard (honest)
- COMPLETE (code + mock/local evidence): normalization/validation, collector & normalizer Lambdas, S3/DynamoDB/TTL logic, exposure integration, contracts, tests, docs.
- PARTIALLY COMPLETE: OSMnx extraction/exports (works on fixture; **no real graph**), Open-Meteo client (**never live**), EventBridge/IAM/CloudWatch (in template, lint/SAM-valid, **not deployed**).
- BLOCKED on access: everything marked LIVE above.
