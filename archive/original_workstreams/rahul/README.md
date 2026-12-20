# HAWA MODE — graph + data pipeline (Rahul Sharma)

Pollution-aware route & departure planning, AWS Winter Hacks. This repo section owns: OSMnx road-graph extraction and the serverless
Open-Meteo → S3 → DynamoDB/S3 pipeline. It is an **exposure-estimation / route-comparison** system — not a medical tool, not live-traffic
navigation, and not roadside measurement. Open-Meteo's global CAMS model is ~45 km / 3-hourly, so PM2.5 is a *regional background*;
route differences come from heuristic road-class multipliers (1.40/1.15/0.95/0.75; unknown → 1.40), not measured emission factors.

Quick start: `pip install -r requirements-dev.txt && make test` · graph: `make graph` · deploy: `./scripts/deploy.sh` · docs in `docs/`.
Docs: ENGINEERING_AUDIT · ARCHITECTURE · DATA_CONTRACTS (handoff to Tejaswee/Sohana/Shreya) · AWS_DEPLOYMENT (+troubleshooting) · TESTING · FINAL_ENGINEERING_REPORT.
Data © OpenStreetMap contributors (ODbL, https://www.openstreetmap.org/copyright); air quality/weather from Open-Meteo (CAMS / national weather services — see https://open-meteo.com/en/license).
AI-tool disclosure: this module was generated with Claude (Anthropic) and reviewed/executed by the owner.
