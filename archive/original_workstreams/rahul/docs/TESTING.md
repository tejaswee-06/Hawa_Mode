# Testing

```bash
python -m pytest                 # 61 passed, 2 skipped (live tests) in the build sandbox
cfn-lint infrastructure/template.yaml   # clean
HAWA_LIVE_AWS=1 python -m pytest backend/tests/test_live_aws.py   # opt-in, needs deployed stack + internet
```
| Requirement (brief §10) | Test(s) | Kind |
|---|---|---|
| Open-Meteo success / timeout / rate limit / 4xx / non-JSON | `test_collector.py` | injected HTTP (no network) |
| Missing, invalid PM2.5, zero is valid | `test_normalizer.py` | unit |
| Stale forecast, timezone conversion, weather missing, malformed, unit check | `test_normalizer.py` | unit |
| Graph extraction, connectivity, directed, one-way, missing geometry, snapping, unreachable, multipliers, export round-trip, reproducible `graph_version` | `test_graph.py` | **real OSMnx pipeline on offline OSM XML fixture** (5 nodes, not Mumbai) |
| Exposure maths, ventilation linearity, no zero-fill, IDW, attach, safe `c_min` | `test_exposure.py` | unit |
| S3 upload/layout, DynamoDB writes/NULL pm25, TTL numeric, app-level expiry, DynamoDB failure counting | `test_aws_integration.py` | **moto (mocked AWS)** |
| Lambda event handling (S3 notification, direct invoke), collector+normalizer handlers, CloudWatch metrics, metric failure isolation | `test_aws_integration.py` | **moto (mocked AWS)** |
| Routing-contract consumer: graph.json alone is enough for Red/Green A*; A* == Dijkstra; heuristic never overestimates (fixture graph only; Tejaswee's real engine is not tested here) | `test_routing_contract.py` | unit |
| Partial-ingestion raises + retry fetches only the missing provider; numpy-safe JSON export | `test_aws_integration.py`, `test_graph.py` | moto / unit |
| API/data contracts | `contracts.py` field checks in graph/aws tests | unit |
| Live Open-Meteo + live AWS | `test_live_aws.py` | **skipped here; not run** |

Mocked ≠ live. No test in this repo has touched real AWS or the real Open-Meteo/Overpass APIs.
Not tested: A* correctness (Tejaswee's module), CloudFormation actually deploying, Lambda cold-start/timeouts in AWS, real Mumbai graph connectivity.

## Static checks (second session, sandbox)
- `cfn-lint infrastructure/template.yaml`: clean. `sam validate --lint`: valid (SAM CLI 1.175.0, offline). `sam build`: both functions built.
- `bandit -r backend scripts`: no findings after replacing one `assert`. `pip-audit -r requirements.txt`: no known vulnerabilities.
- Not possible here: `sam local invoke` (no Docker), any call needing network or AWS credentials.
