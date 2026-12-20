# Hawa Mode — Tejaswee Workstream Validation Report

Validation date: 20 December 2026 (project working date)

## Six validation passes

| Pass | Check | Result |
|---|---|---|
| 1 | Python source compilation (`backend/`, `scripts/`, `tests/`) | PASS — all Python source compiled. |
| 2 | Automated test suite (`python -m pytest -q`) | PASS — 35 tests passed. |
| 3 | Synthetic end-to-end route demo | PASS — fastest and lowest-exposure objectives selected separate fixture paths; output JSON was written. |
| 4 | OSM notebook and SAM template | PASS — notebook is valid nbformat with seven syntax-checked code cells; SAM template parsed with CloudFormation intrinsic tags and expected Lambda resource/runtime. |
| 5 | Windows launcher static validation | PASS — checked CRLF line endings, unique batch labels, menu branches, Python-version detection, dependency install commands, notebook/demo/test/package targets, and wrapper launcher. **The `.bat` was not executed under Windows in this Linux build environment.** |
| 6 | Lambda deployment ZIP | PASS — ZIP integrity verified; handler import succeeded from extracted package; NetworkX is included. Boto3 is provided by the AWS Lambda Python runtime and installed locally via `requirements.txt`. |

## Synthetic demo output

The local fixture deliberately contains two alternatives so both objectives can be tested. It produced: fastest path `A → B → D` (4.24 minutes), lowest fixture-exposure path `A → C → D` (11.25 minutes), and a fixture exposure-index reduction of 59.39%.

**These are synthetic test values only. They are not real Bandra–Goregaon routes, Mumbai PM2.5 measurements, or a product performance claim.**

## Windows launcher

- Double-click `RUN_HAWA_MODE.bat`.
- Option 1 creates `.venv`, installs `requirements-dev.txt` and `requirements-geospatial.txt`, then opens the OSM graph notebook.
- Options 2–4 run the synthetic demo, tests, and Lambda ZIP build.
- The launcher requires Windows, Python 3.11/3.12/3.13 and internet access for first-time package installation.
- It does not automatically download the OSM graph, call AWS, create cloud resources, or deploy Lambda.
- Static checks passed, but Windows runtime behavior still needs confirmation on the user's Windows machine.

## Not tested live

- The notebook's OpenStreetMap/Overpass download: not executed because it requires a live network request and corridor review.
- Open-Meteo live ingestion: Rahul owns that collector; production DynamoDB records are not yet confirmed.
- Live AWS Lambda/API Gateway deployment: not performed; it requires AWS authorization, `graph/graph.json`, populated DynamoDB snapshots and final CORS origin.
- Amplify/frontend integration: Sohana owns this and the frontend has not yet been connected to the route API.

## Known engineering caveats retained in the deliverable

1. Open-Meteo CAMS Global resolution is coarse relative to individual streets. Outputs are estimates, not roadside sensor measurements.
2. OSM road-class multipliers and speeds are project assumptions, not measured emission factors or live traffic.
3. Agreed multiplier/speed ratios are close. A distinct Green path or material exposure reduction is not guaranteed on a spatially uniform background field.
4. The route API selects the common forecast timestamp nearest to `departure_time`, then freezes it for the route. Per-edge arrival-time forecasting and six-hour departure-window ranking remain outside Tejaswee's workstream.
5. Exposure index is `sum(PM2.5_edge × edge_duration_minutes)`, in µg·min/m³. It is not actual absorbed/inhaled dose or a medical safety score.
6. Synthetic assets are test fixtures only; do not present them as real observations.

## Reproducibility

On Windows, extract the workstream ZIP and double-click `RUN_HAWA_MODE.bat`. Choose option 1 for first-time setup and the OSM notebook. To run tests or the local demo directly from a prepared environment, use options 2 and 3. For manual commands, see `README.md`.
