# Hawa Mode — final test & deployment-readiness report

Date: 2026-12-20 · Environment: Linux, Python 3.13 (backend tests), Python 3.12 (Lambda bundle smoke test), Node 22, Google Chrome (headless, Playwright). Windows `.bat` launchers were updated but **not executed on Windows** in this environment.

## 1. Results at a glance

| Check | Result |
|---|---|
| Backend test suite (`pytest backend/tests`) | **226 collected · 221 passed · 0 failed · 5 skipped** (opt-in live tests) — `reports/backend_junit.xml` |
| Frontend production build (`vite build`) | ✅ builds; landing bundle 534 KB (179 KB gzip), app shell lazy-loaded |
| Voice tool contract (`npm run voice:check`) | ✅ 17 tools; JSON matches specs; every spec has an implementation |
| End-to-end browser workflow (Chrome, fixture server) | ✅ 26/26 steps, 0 console errors — `reports/e2e_browser_result.json` |
| Accessibility (axe-core 4.x, WCAG 2.0/2.1 A + AA) | ✅ **0 violations on all 9 pages** — `reports/axe_accessibility_result.json` |
| Reduced motion / effects / text size / click-through | ✅ effects layer removed with OS or Settings reduced motion; text scales to 130 %; buttons under the effects layer clickable; no horizontal overflow at 390 px and 820 px |
| SAM template (`cfn-lint 1.64`) | ✅ 0 errors, 0 warnings |
| Lambda API bundle | ✅ built for arm64 (63 MB unzipped / 18.7 MB zip); x86_64 build of the same bundle smoke-tested under **Python 3.12 with only bundled packages**: `/health` 200, `/route/compare` 200 (+ advisory), `/forecast/status` 200, `/benchmark` 404 (none uploaded), `/forecast/model` 503 with explanation |
| CPCB pipeline in the unified layout | ✅ dataset rebuilt from raw `.gz` (1,014,046 rows; runtime history identical to Shreya's); quick training run completed and promoted (46 s); shipped model loads with scikit-learn 1.8.0 |
| Windows wheels for pinned versions | ✅ scikit-learn 1.8.0 and matplotlib 3.11.2 have `win_amd64` wheels for Python 3.12, 3.13, 3.14 (checked with `pip download --platform win_amd64`) |

## 2. Backend test breakdown

| Group | Tests | Notes |
|---|---|---|
| `tests/unit` (routing, A* vs Dijkstra, exposure, graph, storage, ingestion, departure, voice provisioning) | 119 | +8 new ElevenLabs provisioning tests (fake HTTP: idempotent tool upsert, foreign tools kept, auth errors explained, presets optional, endpoints) |
| `tests/unit/intelligence` | 74 | Shreya's ported tests (genai 100 % of cases, CPCB inference, XKDR cleaning, forecasting/leakage) + 16 new unified tests (strategy, stale refusal, explicit replay, ML on fresh history, persistence fallback, advisory in `/route/compare`, Bedrock failure → fallback, Hinglish, aliases) |
| `tests/integration` | 29 | API contract, pipeline e2e, Lambda/AWS (moto), website extras, **new** infrastructure tests (template rules, cfn-lint, Mangum handler, collector → normalizer chaining) |
| `tests/benchmarks` | 1 | 100-pair benchmark reproducible and A*-optimal |
| `tests/live` | 3 skipped | opt-in (`HAWA_LIVE_TESTS=1`); attempted here and **blocked by this sandbox's network allowlist** (`*.open-meteo.com` → HTTP 403 at the proxy) — run them on your PC with `TEST_HAWA_MODE.bat` |
| `test_rahul_live_aws` | 2 skipped | opt-in (`HAWA_LIVE_AWS=1`); needs the team AWS account |

Bugs found and fixed during testing: (1) `test_stale_snapshot_is_not_used` depended on the wall clock (collector stamped `retrieved_at` with real time even when a fixed clock was injected) — fixed in `ingestion/collector.py`; (2) the advisory validator rejected its own deterministic template because the noun “departure” matched a recommendation regex — fixed with word boundaries; (3) the CPCB model artifact cannot load on scikit-learn 1.10 (`No module named '_loss'`) — pinned to 1.8.0; (4) axe found 2 ARIA errors and ~70 contrast failures — all fixed.

## 3. End-to-end workflow verified in a real browser

Starting from the planner **with no route selected**, using the exact client tools the ElevenLabs agent calls:

1. `plan_route({origin:'bandra', destination:'Goregaon'})` → alias resolved, real `/route/compare` run, navigated to `/app/routes`, numbers returned from the backend (e.g. 29.1 min, 13.3 km, 24.4 µg·h/m³ in fixture mode).
2. Map shows both polylines from the backend geometry; advisory card rendered.
3. `select_route('fastest')` highlights the fastest card/line; `get_route_insights()` colours the route by segment PM2.5 and shows the scale.
4. `evaluate_departure()` opens the departure planner with 6 windows and the engine's recommendation.
5. `set_departure_time('in 2 hours')` recomputes; `get_forecast_status()` reports the ML decision `unavailable_stale_inputs` and `used_for_routes: false`.
6. `get_benchmark()` opens Insights at the benchmark; the forecast-intelligence card renders the backtest table.
7. `navigate_to_page('about')`, `go_back()`, unknown place → supported list, voice-driven high contrast, dock ←/→ navigation, voice panel's honest “not set up” state without credentials, mobile dock fit.

A real spoken conversation could not be tested here: it needs your ElevenLabs API key, Agent ID, a microphone and internet access to ElevenLabs.

## 4. Deployment readiness (truthful)

| Item | State |
|---|---|
| Local Windows run | ready (`START_HAWA_MODE.bat`); frontend pre-built in `frontend/dist` |
| Voice agent | ready; needs your key + Agent ID (`SETUP_VOICE_ASSISTANT.bat` configures everything else) |
| AWS backend | template + bundles validated; **not deployed** — needs the team account in CloudShell (`docs/AWS_DEPLOYMENT.md`) |
| Amplify frontend | `amplify.yml` ready; needs the repo connected and `VITE_API_BASE_URL` set |
| Bedrock | code + IAM ready, off by default; model availability in ap-south-1 must be checked with your account (`scripts/check_bedrock.py`) |
| Real-data benchmark | the shipped benchmark is a labelled **fixture** run; run `scripts/run_benchmark.py` after building the real graph |
| Live ML forecast | intentionally not used: bundled CPCB data ends 2026-11-08 (42 days old) |
