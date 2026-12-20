# Known Limitations

## Blocked in the build environment (to be done on your PC)
1. **Real Mumbai graph not included.** The proxy blocked Overpass (`overpass-api.de` → HTTP 403). `RUN_HAWA_MODE.bat` builds it on first run (internet, 1–5 min). The extraction code path has only been run on OSM XML fixtures.
2. **Open-Meteo never called live here** (`*.open-meteo.com` → HTTP 403). A one-off browser fetch to verify the response format was blocked by auto mode. The parser follows the documented format and Rahul's fixtures. Run `TEST_HAWA_MODE.bat` → answer **Y** to the live tests (or `python scripts/verify_providers.py`) to confirm:
   - `domains=cams_global` is accepted;
   - the unit string is `μg/m³`;
   - `utc_offset_seconds = 19800`;
   - a multi-location request returns a list.
3. **BAT files not executed on Windows** (Linux build). They passed static checks, and the pinned packages resolve to Windows wheels.
4. **ML not evaluated on real data.** It needs history: `scripts/run_ml_evaluation.py --fetch-history`.
5. **Benchmark not run on the real graph or real data.** Run `scripts/run_benchmark.py` after the graph and an ingestion exist.

## Modelling limitations (by design; disclosed in every API response)
- CAMS global is ~45 km and 3-hourly native. All five anchors usually share one cell, so the background PM2.5 is spatially uniform. **Route differences then come almost entirely from the heuristic road multipliers.**
- With the agreed values, multiplier ÷ speed is nearly equal across classes:
  - 1.40/30 = 0.0467
  - 1.15/24 = 0.0479
  - 0.95/20 = 0.0475
  - 0.75/16 = 0.0469

  So exposure per metre barely depends on road class. Expect many `no_meaningful_difference` verdicts, and Green routes that are slower for little gain. The fixture benchmark shows exactly this. The system reports it honestly instead of forcing a winner. (Tejaswee had flagged this; it is a masterplan parameter question, not a code bug.)
- Speeds are fixed free-flow assumptions, not live traffic.
- The exposure index is not an inhaled or absorbed dose. No ventilation-rate (inhaled-mass) estimate is produced.
- Each A* search uses a frozen departure snapshot (masterplan 10D). Rigorous time-dependent shortest paths (time-expanded graph) are a stretch goal.
- The departure tolerance (10 %) is a declared band, not a statistical confidence interval.
- Named locations are two approximate locality points. Any lat/lon inside the corridor works.
- The ML target is CAMS's own archived series, not independent ground truth.

## Out of scope
- AWS deployment: postponed. Nothing was deployed; there is no live AWS evidence.
- Bedrock advisory (Shreya's workstream): the deterministic `comparison.message` / `recommendation.message` text serves as the fallback.
- Frontend (Sohana).
- Pushing to GitHub: no approval given, and the repository is empty.
