# Test Report

Environment: Linux, Python 3.13.18, packages exactly as pinned in `requirements-dev.txt`. Date: 2026-12-20.
The results below are actual runs in this build environment. Windows execution of the BAT files was **not** possible here (see section 4).

## 1. Integrated suite — `python -m pytest tests`

**135 collected: 130 passed, 0 failed, 0 errors, 5 skipped** (~10 s)

| Area | Tests | Result |
|---|---|---|
| `tests/unit` | 111 | 109 passed, 2 skipped (live AWS, opt-in; AWS postponed) |
| `tests/integration` | 20 | 20 passed |
| `tests/benchmarks` | 1 | passed (100 OD pairs) |
| `tests/live` | 3 | skipped (live Open-Meteo, opt-in with `HAWA_LIVE_TESTS=1`) |

Coverage against the brief's checklist:

| # | Required test | Where | Status |
|---|---|---|---|
| 1 | Original tests | `archive/original_workstreams/*` run unchanged; Rahul's tests also ported (`tests/unit/test_rahul_*`) | PASS |
| 2 | Graph extraction | `test_rahul_graph.py` (real OSMnx on XML fixture), `scripts/make_fixtures.py` | PASS (offline XML; live Overpass not reachable) |
| 3 | Graph loading | `test_graph_loader.py` | PASS |
| 4 | Connectivity | `test_rahul_graph.py::test_connectivity_and_reachability`, validation in extraction | PASS |
| 5 | Open-Meteo response | `test_rahul_collector.py` (retries, 429, 4xx, timezone, location count, malformed) | PASS (injected HTTP) |
| 6 | Normalization | `test_rahul_normalizer.py`, `test_storage_and_schema.py` | PASS |
| 7 | Exposure | `test_exposure_environment.py` (hand-calculated 50 µg·h/m³, scaling, timestamps) | PASS |
| 8 | A* vs Dijkstra | `test_astar.py` (fixture graph, 60 pairs × 2 objectives; 15 random graphs; admissibility vs reverse Dijkstra) + benchmark 100/100 | PASS |
| 9 | Missing data | fallback, no-zero, gap, stale, missing provider values end-to-end | PASS |
| 10 | API | `test_api.py` (all endpoints, error codes, Swagger, 503 when graph missing) | PASS |
| 11 | Integration | `test_pipeline_e2e.py`, `test_lambda_and_aws_compat.py` (moto) | PASS |
| 12 | Departure scoring | `test_departure_scoring.py` | PASS |
| 13 | ML validation | `test_forecasting.py`: leakage, split/purge, rolling folds, insufficient data, persistence | PASS (mechanics only, synthetic) |
| 14 | Local end-to-end | `test_pipeline_e2e.py` + uvicorn smoke runs | PASS |
| — | Live Open-Meteo | `tests/live/test_live_open_meteo.py`, `scripts/verify_providers.py` | **NOT RUN**: no network route here (proxy 403); browser fetch blocked by auto mode |

## 1b. Bug found by verifying the packaged ZIP
Extracting the ZIP into a clean folder and running `setup_local.py` showed that the generated `.env` (with explicit live paths) redirected **fixture mode** to the live graph/SQLite paths. Fixture mode would then fail to find its graph, and synthetic records could be written to the live store. Fixed in `backend/config.py` (fixture mode always uses separate paths) and `HawaService._mode_filter` (live mode drops any synthetic record). Two regression tests were added. The suite was rerun from a fresh extraction of the final ZIP.

## 2. Original workstream suites (unchanged code in `archive/`)

| Suite | Result |
|---|---|
| Tejaswee | 35 passed |
| Rahul | 61 passed, 2 skipped (live AWS) |

## 3. Benchmark (FIXTURE — code verification only, not Mumbai results)

`reports/benchmark/benchmark_latest_fixture.md`, seed 42, 100 pairs:
- 100/100 succeeded.
- A* = Dijkstra on 100/100 pairs for both objectives.
- Mean explored nodes, A* vs Dijkstra: 51 vs 125 (fastest), 100 vs 124 (cleanest).
- Latency p50 0.38 ms / p95 0.63 ms on the 236-node fixture.

The exposure and time-penalty numbers in that file come from synthetic data and must not be quoted as results.

## 4. Static and packaging checks

| Check | Result |
|---|---|
| Pinned requirements resolve to **win_amd64 binary wheels**: `pip download --platform win_amd64 --only-binary=:all:` | Python 3.12: 62 wheels OK · 3.13: OK · 3.14: OK · **3.11: fails** (networkx 3.7 needs ≥ 3.12), so the launcher accepts 3.12–3.14 |
| BAT static validation | CRLF line endings, ASCII only, all `goto`/`call` labels exist, no duplicate labels, no parenthesised blocks |
| BAT executed on Windows | **Not possible in this Linux environment.** Please run once on Windows. |
| `cfn-lint infrastructure/template.yaml` | exit 0 |
| Ingestion Lambda bundle import | OK, no heavy dependencies |
| Sample responses validate against the typed pydantic models | OK |

## 5. ML evaluation (real data)

`reports/ml/ml_evaluation_latest.md`: **status `insufficient_data`**. No real curated PM2.5 history exists in this environment, and synthetic data is refused by design. No model was trained on real data, so no accuracy is claimed.
