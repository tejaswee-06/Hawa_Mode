# Hawa Assistant — the voice agent that operates the website

## What you do vs. what is automated

| You | Automated |
|---|---|
| Create an ElevenLabs API key (Agents access) and a blank agent | System prompt, first message, base language |
| Run `SETUP_VOICE_ASSISTANT.bat` and paste the key + Agent ID | 17 client tools created/updated **by name** (idempotent) and attached to the agent |
| Press the mic (or Alt+V) and talk | Private auth (signed URL), Hindi/Marathi presets + language detection where the plan allows |
| | Re-provisioning on server start only when `voice/` changed (hash in `backend/data/voice_agent_state.json`) |

Manual alternative: `python backend/scripts/setup_voice_agent.py --force`, or `POST /api/voice/provision` from the same computer. `GET /api/voice/agent-config` shows what is configured (never secrets).

## How a request flows

1. Browser → `GET /api/voice/signed-url` → the server calls ElevenLabs with `xi-api-key` and returns only a short-lived signed URL.
2. `@elevenlabs/client` opens the conversation with the **client tools** from `frontend/src/lib/voiceTools.js`.
3. The agent calls a tool → the tool acts on the *same* app state and API as the buttons (`useHawa().compare`, React Router navigation, the settings store) → returns JSON with `ok: true/false` only after the app confirmed the action (URL changed, backend result arrived).
4. The agent speaks a short summary using only numbers from the tool result. New results and page changes are also pushed as contextual updates.

Safeguards: identical tool calls within 1.5 s return the previous answer (no loops, no duplicate API calls); identical `/route/compare` requests are de-duplicated in flight and reused for 5 minutes; tool errors become readable `ok:false` answers with a fix; unknown places return the supported list instead of a guess.

## The 17 tools

| Tool | Does |
|---|---|
| `get_app_context` | current page, planner journey, server/data mode, selected route, settings, latest result summary |
| `navigate_to_page(page)` | home, planner, routes, departure, insights, about, contact, help, settings |
| `plan_route(origin, destination, departure_time?, leave_in_hours?)` | parses places (aliases like “Bandra”, Hindi spellings), times (“6 pm”, “in 2 hours”, “tomorrow 9am”), runs the comparison, opens the map |
| `compare_routes()` | compares the planner's journey (default Bandra West → Goregaon West) |
| `select_route(route)` | `fastest` / `lowest_exposure`; highlights it and returns its metrics |
| `evaluate_departure(departure_time?)` | opens the departure planner; six windows + recommendation + confidence |
| `set_departure_time(...)` | changes the time and recomputes |
| `swap_direction()` | reverses the journey |
| `get_route_insights(show_on_map?)` | colours the route by modelled PM2.5; per-route PM range, road-type mix, coverage, warnings, explanation |
| `explain_result()` | the grounded two-sentence advisory and its facts |
| `get_forecast_status()` | freshness, horizon, resolution, missing/stale counts, ML decision and reasons |
| `get_benchmark(show?)` | 100-OD benchmark summary; opens Insights at the benchmark |
| `get_accessibility_settings()` / `update_accessibility_settings(setting, value)` | contrast, motion, text size, effects, hands-free view, language, underlined links |
| `save_journey()` | saves the planner journey in this browser |
| `start_onboarding_tour()` / `go_back()` | tour; browser back |

Specs: `frontend/src/lib/voiceToolSpecs.js` → `npm run voice:tools` writes `voice/client_tools.json`; `npm run voice:check` (also run by the Amplify build) fails if they drift or a tool has no implementation.

## Hands-free use

- **Alt + V** anywhere starts/ends a conversation; the dock mic does the same (from the landing page it opens the app and starts).
- **Hands-free view** (Settings, or say “hands-free view”): full-screen, large text of what you said and what the assistant answered, three large buttons.
- Languages: the prompt answers in English, Hindi or Marathi; speech recognition for Hindi/Marathi depends on your ElevenLabs plan (the setup report says whether the presets were accepted).

## Testing without a microphone

Set `localStorage.setItem('hawa.debugTools','1')` in the browser console and reload: the exact tools the agent uses are exposed as `window.hawaVoiceTools`, e.g. `await hawaVoiceTools.plan_route({origin:'bandra', destination:'goregaon'})`. The automated browser test (`reports/FINAL_TEST_REPORT.md`) drives the full workflow this way.

## Limits

- A real conversation needs your ElevenLabs credentials and internet; without them the panel says “not set up” and nothing is simulated.
- The assistant never calculates routes itself, never invents numbers and gives no medical advice; with fixture data it says the numbers are synthetic.
