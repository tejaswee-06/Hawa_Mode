/**
 * Names, descriptions and parameters of the Hawa Assistant client tools.
 * Dependency-free so Node can read it: `npm run voice:tools` writes ../../voice/client_tools.json,
 * which scripts/setup_voice_agent.py registers on the ElevenLabs agent.
 * The implementations are in voiceTools.js (buildClientTools) and must cover every name here.
 */
export const PAGE_KEYS = ['home', 'planner', 'routes', 'departure', 'insights', 'about', 'contact', 'help', 'settings']

/** Tools that may wait for a full route comparison (backend A* + six departure windows). */
export const SLOW_TOOLS = ['plan_route', 'compare_routes', 'select_route', 'evaluate_departure', 'set_departure_time', 'swap_direction', 'get_route_insights', 'explain_result']

const str = (description, extra = {}) => ({ type: 'string', description, ...extra })
const num = (description) => ({ type: 'number', description })

export const TOOL_SPECS = [
  { name: 'get_app_context', description: 'Read the real current page, planner journey, server status, data mode, selected route, settings and the latest route result. Call before describing anything on screen.', properties: {}, required: [] },
  { name: 'navigate_to_page', description: 'Open a page of the website and wait until it is shown.', properties: { page: str('Page to open.', { enum: PAGE_KEYS }) }, required: ['page'] },
  { name: 'plan_route', description: 'Plan a journey end to end: set origin, destination and departure, run the real route comparison, open the route map and return the computed facts. Use whenever the user names places.', properties: { origin: str('Start place, e.g. "Bandra West", or "lat, lon".'), destination: str('End place, e.g. "Goregaon West", or "lat, lon".'), departure_time: str('Optional: "now", "in 2 hours", "5 pm", "17:30", "tomorrow 9am" or ISO time (IST).'), leave_in_hours: num('Optional: hours from now (0-48). Use instead of departure_time for "leave in N hours".') }, required: ['origin', 'destination'] },
  { name: 'compare_routes', description: 'Compare the fastest and lowest-exposure routes for the journey currently in the planner (default Bandra West to Goregaon West), show the map and return the facts. Reuses an identical recent result.', properties: {}, required: [] },
  { name: 'select_route', description: 'Highlight one route on the map and return its metrics. Runs the comparison first if none exists.', properties: { route: str('Which route.', { enum: ['fastest', 'lowest_exposure'] }) }, required: ['route'] },
  { name: 'evaluate_departure', description: 'Open the departure planner and return the next six departure windows with the lowest modelled exposure window, compared with leaving now. Optionally first change the departure time.', properties: { departure_time: str('Optional new departure, e.g. "6 pm".'), leave_in_hours: num('Optional hours from now.') }, required: [] },
  { name: 'set_departure_time', description: 'Change the planned departure time and recalculate the routes and departure windows.', properties: { departure_time: str('e.g. "now", "in 1 hour", "18:30", "tomorrow 8am".'), leave_in_hours: num('Optional hours from now.') }, required: [] },
  { name: 'swap_direction', description: 'Reverse the journey (swap origin and destination) and recalculate.', properties: {}, required: [] },
  { name: 'get_route_insights', description: 'Show PM2.5 along the routes on the map and return pollution levels per route, road-type mix, data coverage, warnings and the grounded explanation.', properties: { show_on_map: { type: 'boolean', description: 'Colour the selected route by modelled PM2.5 (default true).' } }, required: [] },
  { name: 'explain_result', description: 'Return the grounded two-sentence explanation of the current result and the facts behind it.', properties: {}, required: [] },
  { name: 'get_forecast_status', description: 'Return the air-quality data status: latest retrieval, forecast horizon, model resolution, stale/missing records, and whether the CPCB machine-learning model is used and why.', properties: {}, required: [] },
  { name: 'get_benchmark', description: 'Return the 100 origin-destination benchmark summary and optionally open it on the insights page.', properties: { show: { type: 'boolean', description: 'Open the insights page at the benchmark (default true).' } }, required: [] },
  { name: 'get_accessibility_settings', description: 'Return the current accessibility and display settings.', properties: {}, required: [] },
  { name: 'update_accessibility_settings', description: 'Change one accessibility or display setting.', properties: { setting: str('Setting to change.', { enum: ['high_contrast', 'reduce_motion', 'text_size', 'visual_effects', 'hands_free_view', 'language', 'underline_links'] }), value: str('on | off | normal | large | largest | english | hinglish | system') }, required: ['setting', 'value'] },
  { name: 'save_journey', description: 'Save the current planner journey in this browser.', properties: {}, required: [] },
  { name: 'start_onboarding_tour', description: 'Open the first-time walkthrough on screen.', properties: {}, required: [] },
  { name: 'go_back', description: 'Go back to the previous page.', properties: {}, required: [] },
]

