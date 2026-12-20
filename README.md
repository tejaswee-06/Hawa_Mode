# Hawa Mode — pollution-aware route & departure planning

Hawa Mode compares the **fastest** route with the route of **lowest estimated PM2.5 exposure** for the pilot corridor **Bandra West ↔ Goregaon West, Mumbai**, and checks whether leaving within the next six hours would lower that exposure. One project, one server, one website:

- **Landing page** at `/` and the **application** under `/app` — planner, route map, departure planner, insights, about, help, settings & accessibility, contact.
- **One FastAPI backend** under `/api` — routing engine (two A* searches), exposure maths, Open-Meteo ingestion, departure engine, 100-OD benchmark, CPCB-trained forecasting layer, grounded Amazon Bedrock advisory, ElevenLabs voice endpoints.
- **Hawa Assistant** — an ElevenLabs voice agent that operates the whole website (plans routes, opens pages, compares departure times, changes settings) like an in-car assistant.
- **AWS-ready** — validated SAM template (re-uses the team's existing S3 bucket), Lambda bundles, Amplify build spec.

> Hawa Mode **estimates** exposure. PM2.5 on roads comes from the Open-Meteo/CAMS global model (~45 km grid, 3-hourly native) plus declared road-type multipliers. It is not a roadside measurement, not a dose and not medical advice. Travel times are modelled free-flow times, not live traffic.

---

## 1. Start it on Windows (one click)

1. Extract the ZIP (right-click → **Extract All**).
2. Double-click **`START_HAWA_MODE.bat`**.
3. The browser opens **http://127.0.0.1:8000**.

The launcher finds (or offers to install) 64-bit Python 3.12–3.14, creates `backend\.venv`, installs the pinned packages (first run 3–10 min, needs internet), builds the real Mumbai road graph from OpenStreetMap once (1–5 min), and starts the server. Choose **2** at the graph prompt — or run `START_HAWA_MODE.bat fixture` — for the clearly labelled synthetic demo. Node.js is **not** needed: the website is pre-built in `frontend\dist`.

## 2. Turn on the voice assistant — you only paste two values

1. In ElevenLabs: **Developers → API keys → Create key** (give it access to *ElevenLabs Agents*), and **Agents → Create agent → Blank agent** (any name). Copy the key and the Agent ID (`agent_…`).
2. Double-click **`SETUP_VOICE_ASSISTANT.bat`**, paste the key (hidden while typing) and the Agent ID.

That is all. The script then configures the agent for you through the ElevenLabs API: the system prompt and first message from `voice/`, all **17 client tools** (created or updated by name, never duplicated), private signed-URL authentication, and — where your plan supports it — Hindi and Marathi presets and language detection. The server also re-checks this on every start and only re-applies it when the prompt or tools change. You never edit the agent by hand.

Then press the **gold microphone** in the bottom dock (or **Alt + V**), allow the microphone, and talk:

| Say… | The assistant… |
|---|---|
| “Plan my journey from Bandra to Goregaon at 6 pm.” | fills the planner, runs the real comparison, opens the map, reads the result |
| “Show me the route with lower PM2.5 exposure.” | highlights the green route and reads its numbers |
| “Is it better to leave now or later?” | opens the departure planner and reads the six windows |
| “Show me the pollution levels along the route.” | colours the route by modelled PM2.5 and explains it |
| “Are these readings reliable?” / “What does the forecast say?” | reads data freshness, model resolution, ML status |
| “Take me to insights.” · “Go back.” · “Make the text bigger.” · “Hands-free view.” | navigates / changes settings |

No route needs to be selected first. The key stays in `backend\.env` on the server; the browser only ever gets a short-lived signed URL. Details: [`docs/VOICE_AGENT.md`](docs/VOICE_AGENT.md).

## 3. What is where

```text
START_HAWA_MODE.bat          one-click launcher (website + API)
SETUP_VOICE_ASSISTANT.bat    paste ElevenLabs key + agent id; configures the agent automatically
amplify.yml                  AWS Amplify build spec for the frontend
voice/                       agent prompt, first message, client_tools.json (generated from the frontend specs)
frontend/                    React 19 + Vite website (pre-built in frontend/dist)
  src/components/global/       bottom Dock + site-wide PixelSnow/SwarmCursor layer
  src/components/voice/        Hawa Assistant panel + hands-free view
  src/lib/voiceTools.js        the 17 tools the voice agent uses to operate the app
  src/lib/settings.js          accessibility settings store (contrast, motion, text size, effects…)
  src/pages/                   Planner, Routes, Departure, Insights, About, Help, Settings, Contact
backend/                     the single FastAPI application
  backend/api/app.py           API entry point (all routes)      backend/api/site.py  website + API on :8000
  backend/routing/, exposure/  A* engines and exposure maths     backend/departure/   the departure engine
  backend/ingestion/           Open-Meteo collector/normalizer   backend/benchmark/   100-OD benchmark + charts
  backend/intelligence/        CPCB forecasting, data-source strategy, Bedrock advisory (Shreya's workstream)
  backend/aws/lambdas/         API (Mangum), collector, normalizer handlers
  backend/voice_agent.py       ElevenLabs agent auto-configuration
  infrastructure/template.yaml SAM template (cfn-lint clean)
  data/cpcb/                   CPCB raw extract (gz) + runtime station history; models/ trained forecaster
  reports/                     benchmark, model evaluation, data-quality reports and charts
docs/                        architecture, API, AWS deployment, voice agent, integration map
reports/                     final test report and JUnit results
```

## 4. Configuration

`backend/.env` is created from `backend/.env.example` on first start. Important values:

| Variable | Purpose |
|---|---|
| `HAWA_DATA_MODE` | `live` (real graph + Open-Meteo) or `fixture` (synthetic demo, labelled everywhere) |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID` | voice assistant (server-side only; set by `SETUP_VOICE_ASSISTANT.bat`) |
| `HAWA_ENABLE_BEDROCK`, `BEDROCK_MODEL_ID` | optional Bedrock advisory; deterministic fallback otherwise |
| `HAWA_VENTILATION_M3_PER_MIN` | constant for the secondary “estimated inhaled mass” display (default 0.0125) |
| `HAWA_STORAGE_BACKEND` | `local` (default) or `aws` (S3 + DynamoDB, used in Lambda) |

Never create a `VITE_ELEVENLABS_*` variable: anything starting with `VITE_` is shipped to the browser. Frontend-only variables are in `frontend/.env.example`.

## 5. Developing and testing

```bat
:: API + built site on :8000 (from backend\, inside .venv)
python -m uvicorn backend.api.site:app --reload --port 8000
:: frontend with hot reload on :5173 (Node 20+), /api proxied to :8000
cd frontend && npm install && npm run dev
npm run build            :: rebuild frontend\dist
npm run voice:tools      :: regenerate voice\client_tools.json after changing a tool spec
:: backend tests (226 tests; live-network ones are opt-in)
cd backend && python -m pytest tests
```

Useful scripts (in `backend\scripts`): `run_benchmark.py --pairs 100 --seed 42`, `run_ingestion.py`, `build_cpcb_dataset.py`, `train_cpcb_models.py`, `check_bedrock.py`, `setup_voice_agent.py --force`, `package_lambda.sh all`.

## 6. Data sources, and how they are kept apart

| Source | Used for | Never used for |
|---|---|---|
| Open-Meteo Air Quality (CAMS global) + Weather | PM2.5 on road edges, departure windows | — |
| OpenStreetMap (OSMnx drive graph) | directed road graph, one-way rules | — |
| XKDR / CPCB CAAQM station history (2020 → 2026-11-08) | training & evaluating the station forecaster | current air quality, road edges |
| CPCB-trained HistGradientBoosting | station forecast +1…+6 h, **only** when promoted and station data ≤ 6 h old | road edges |
| Persistence baseline | fallback station forecast when the model can’t run | — |
| Amazon Bedrock | wording a two-sentence explanation of computed facts | numbers, rankings, recommendations |

The bundled CPCB history ends on 2026-11-08, so today the app says plainly that **no live ML forecast is made**; routing is unaffected. The historical backtest (MAE gains of 7–23 % over persistence at +1…+6 h) describes past station performance, not live accuracy.

## 7. AWS

Everything is prepared, nothing is deployed from here. Follow [`docs/AWS_DEPLOYMENT.md`](docs/AWS_DEPLOYMENT.md) in AWS CloudShell: it re-uses `s3://hawa-mode-team-twopointers-2026` (graph already at `graphs/latest/graph.json`), prefixes every resource with `hawamode-`, and lists what may cost money.

## 8. Honest limits

- ~45 km model grid: one CAMS cell can cover the whole corridor; route differences come mainly from road-type multipliers (1.40 / 1.15 / 0.95 / 0.75), which are declared heuristics.
- Differences inside the 10 % uncertainty band are reported as “no meaningful difference”.
- Bandra–Goregaon is an engineering pilot corridor, not validated interstate navigation.
- Saved journeys and settings stay in your browser only; contact messages are stored in `backend/data/feedback/`.

Attribution: map data © OpenStreetMap contributors (ODbL); air quality © Open-Meteo / Copernicus CAMS (CC BY 4.0); CPCB data via XKDR India Air Quality Database (CC BY 4.0); visual effects from React Bits (PixelSnow, SwarmCursor).
