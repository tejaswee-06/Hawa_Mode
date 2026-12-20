/**
 * Hawa Assistant client tools: the ElevenLabs agent operates the real website through these.
 *
 * Every tool acts on the same state and the same backend API as the buttons on screen, and
 * returns only facts the app has confirmed (route numbers come from /route/compare, never from
 * the model). A tool never reports success before the app has actually done the thing:
 * navigation waits for the URL to change, comparisons wait for the backend result.
 *
 * The tool names, descriptions and parameters below are the single source of truth: the
 * backend script scripts/setup_voice_agent.py registers exactly these on the ElevenLabs agent
 * (it reads voice/client_tools.json, generated from lib/voiceToolSpecs.js by `npm run voice:tools`;
 * `npm run voice:check` fails if the two ever differ).
 */
import { api, istNow, placeLabel } from './api'
import { getSettings, setSettings } from './settings'
import { PAGE_KEYS, TOOL_SPECS } from './voiceToolSpecs'

export { TOOL_SPECS }

export const PAGES = {
  home: '/',
  planner: '/app',
  routes: '/app/routes',
  departure: '/app/departure',
  insights: '/app/insights',
  about: '/app/about',
  contact: '/app/contact',
  help: '/app/help',
  settings: '/app/settings',
}
export const PAGE_NAMES = Object.fromEntries(Object.entries(PAGES).map(([k, v]) => [v, k]))

/* ----------------------------------------------------------------------------- helpers */

const r1 = (v) => (typeof v === 'number' && Number.isFinite(v) ? Math.round(v * 10) / 10 : null)
const pct = (f) => (typeof f === 'number' ? Math.round(f * 100) : null)
const json = (o) => JSON.stringify(o)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const FALLBACK_PLACES = ['Bandra West', 'Khar West', 'Santacruz West', 'Vile Parle West', 'Juhu', 'Andheri West', 'Jogeshwari West', 'Goregaon West']
const LOCAL_ALIASES = {
  bandra: 'Bandra West', khar: 'Khar West', santacruz: 'Santacruz West', 'santa cruz': 'Santacruz West',
  'vile parle': 'Vile Parle West', parle: 'Vile Parle West', andheri: 'Andheri West', jogeshwari: 'Jogeshwari West',
  goregaon: 'Goregaon West', juhu: 'Juhu',
  // common Hindi / Marathi transliterations heard by speech recognition
  'बांद्रा': 'Bandra West', 'वांद्रे': 'Bandra West', 'गोरेगांव': 'Goregaon West', 'अंधेरी': 'Andheri West',
  'जुहू': 'Juhu', 'खार': 'Khar West', 'सांताक्रूज़': 'Santacruz West', 'विले पार्ले': 'Vile Parle West', 'जोगेश्वरी': 'Jogeshwari West',
}

/** Text or "lat, lon" -> planner place, or { error }. */
export function parsePlace(text, meta) {
  const raw = String(text ?? '').trim()
  if (!raw) return { error: 'missing' }
  const m = raw.match(/^\s*(-?\d{1,2}\.\d+)\s*[, ]\s*(-?\d{2,3}\.\d+)\s*$/)
  if (m) return { place: { kind: 'coords', lat: m[1], lon: m[2] } }
  const places = meta?.locations?.length ? meta.locations.map((l) => l.name) : FALLBACK_PLACES
  const aliases = { ...LOCAL_ALIASES, ...(meta?.aliases || {}) }
  const key = raw.toLowerCase().replace(/[(),.]/g, ' ').replace(/\b(mumbai|station|area|side)\b/g, ' ').replace(/\s+/g, ' ').trim()
  const exact = places.find((p) => p.toLowerCase() === key)
  if (exact) return { place: { kind: 'named', name: exact } }
  const keyNoW = key.replace(/\s+(west|w)$/, '')
  const alias = aliases[key] || aliases[keyNoW]
  if (alias && places.includes(alias)) return { place: { kind: 'named', name: alias } }
  const partial = places.filter((p) => p.toLowerCase().includes(keyNoW) || keyNoW.includes(p.toLowerCase().replace(/ west$/, '')))
  if (partial.length === 1) return { place: { kind: 'named', name: partial[0] } }
  return { error: partial.length > 1 ? 'ambiguous' : 'unknown', candidates: partial.length ? partial : places }
}

/** "now" | "in 2 hours" | "5 pm" | "17:30" | "tomorrow 9am" | ISO -> { date, time, note } in IST. */
export function parseDeparture(departure_time, leave_in_hours) {
  if (typeof leave_in_hours === 'number' && Number.isFinite(leave_in_hours)) {
    const h = Math.max(0, Math.min(48, leave_in_hours))
    return { ...istNow(h), note: h ? `in ${h} hour(s)` : 'now' }
  }
  const s = String(departure_time ?? '').trim().toLowerCase()
  if (!s || /^(now|right now|abhi|immediately|asap)$/.test(s)) return { ...istNow(0), note: 'now' }
  const rel = s.match(/^in\s+(\d+(?:\.\d+)?)\s*(hour|hr|h|minute|min|m)/)
  if (rel) {
    const n = parseFloat(rel[1])
    const hours = /^h/.test(rel[2]) ? n : n / 60
    return { ...istNow(hours), note: `in ${rel[1]} ${rel[2]}` }
  }
  const iso = s.match(/^(\d{4}-\d{2}-\d{2})[t ](\d{2}):(\d{2})/)
  if (iso) return { date: iso[1], time: `${iso[2]}:${iso[3]}`, note: 'exact time' }
  const t = s.match(/(\d{1,2})(?::|\.)?(\d{2})?\s*(am|pm|a\.m\.|p\.m\.)?/)
  if (!t) return null
  let hh = parseInt(t[1], 10)
  const mm = t[2] ? parseInt(t[2], 10) : 0
  const ap = (t[3] || '').replace(/\./g, '')
  if (ap === 'pm' && hh < 12) hh += 12
  if (ap === 'am' && hh === 12) hh = 0
  if (/evening|shaam|night|raat/.test(s) && hh < 12) hh += 12
  if (hh > 23 || mm > 59) return null
  const today = istNow(0)
  let date = today.date
  let note = 'today'
  const wanted = `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`
  if (/tomorrow|kal/.test(s) || wanted < today.time.slice(0, 5)) {
    date = istNow(24).date
    note = /tomorrow|kal/.test(s) ? 'tomorrow' : 'tomorrow (that time has already passed today)'
  }
  return { date, time: wanted, note }
}

async function waitFor(check, timeout = 3000) {
  const t0 = Date.now()
  while (Date.now() - t0 < timeout) {
    if (check()) return true
    await sleep(50)
  }
  return check()
}

function routeFacts(r) {
  if (!r) return null
  const seg = (r.segments || []).map((s) => s.pm25_edge_ug_m3).filter((v) => typeof v === 'number')
  return {
    duration_min: r1(r.duration_min),
    distance_km: r1(r.distance_km),
    exposure_index_ug_h_m3: r1(r.exposure_index_ug_h_m3),
    mean_pm25_ug_m3: r1(r.mean_pm25_ug_m3),
    segment_pm25_min_max_ug_m3: seg.length ? [r1(Math.min(...seg)), r1(Math.max(...seg))] : null,
    data_coverage_percent: pct(r.coverage_time_fraction),
    exposure_status: r.exposure_status,
  }
}

/** Compact, factual summary of a /route/compare response for the agent. Real numbers only. */
export function summarizeResult(res) {
  if (!res) return null
  const c = res.comparison || {}
  const dw = res.departure_windows
  return {
    data_mode: res.data_mode,
    demo_data_warning: res.data_mode_warning || null,
    origin: res.request?.origin?.name || `${r1(res.request?.origin?.lat)}, ${r1(res.request?.origin?.lon)}`,
    destination: res.request?.destination?.name || `${r1(res.request?.destination?.lat)}, ${r1(res.request?.destination?.lon)}`,
    departure_local: res.request?.departure?.local,
    fastest_route: routeFacts(res.fastest_route),
    lowest_exposure_route: routeFacts(res.cleanest_route) || 'unavailable (no valid PM2.5 forecast for this departure)',
    verdict: c.verdict,
    exposure_reduction_percent: r1(c.exposure_reduction_percent),
    extra_travel_time_min: r1(c.extra_travel_time_min),
    recommended_route: c.recommended_route === 'cleanest' ? 'lowest_exposure' : c.recommended_route,
    comparison_message: c.message,
    departure_recommendation: dw?.recommendation?.message || null,
    departure_confidence: dw?.confidence_status || null,
    advisory: res.advisory?.explanation || null,
    air_data_retrieved_at: res.source_metadata?.environment?.retrieved_at_max || null,
    model_resolution: '~45 km Open-Meteo CAMS global model; route differences come mainly from road-type multipliers',
    units: { exposure: 'µg·h/m³ estimated concentration-time index (not a dose)', pm25: 'µg/m³ modelled concentration' },
  }
}

function departureFacts(res) {
  const dw = res?.departure_windows
  if (!dw) return { available: false, reason: 'Departure windows were not evaluated.' }
  return {
    status: dw.status,
    confidence: dw.confidence_status,
    recommendation: dw.recommendation?.message || dw.reason || null,
    best_departure_local: dw.recommendation?.best_departure?.local || null,
    improvement_vs_now_percent: r1(dw.recommendation?.improvement_vs_now_percent),
    windows: (dw.candidates || []).map((c) => ({
      leave_at: c.departure?.local,
      status: c.status,
      lowest_exposure_index: r1(c.cleanest_exposure_ug_h_m3),
      fastest_route_exposure_index: r1(c.fastest_exposure_ug_h_m3),
      duration_min: r1(c.cleanest_duration_min),
    })),
    caveat: dw.caveat,
  }
}

/* ----------------------------------------------------------------------------- tool specs */

/* ----------------------------------------------------------------------------- tools */

/**
 * @param {() => {hawa: object, navigate: Function, pathname: string, openTour: Function, setMapOverlay: Function}} get
 *   Returns the live app handles (read through a ref so tools always see the current state).
 */
export function buildClientTools(get) {
  const go = async (page) => {
    const path = PAGES[page]
    const { navigate } = get()
    if (get().pathname.replace(/\/$/, '') !== path.replace(/\/$/, '') || path === '/') navigate(path)
    const ok = await waitFor(() => get().pathname.replace(/\/$/, '') === path.replace(/\/$/, '') || (path === '/' && get().pathname === '/'))
    return ok
  }

  const runCompare = async (journey, opts) => {
    const { hawa } = get()
    const pending = hawa.compare(journey, opts) // sets the loading state synchronously
    await go('routes') // the user sees the loading state, then the result, on the map page
    const res = await pending
    const run = hawa.runRef.current
    if (!res) {
      const e = run.error
      return { ok: false, error: e?.message || 'The comparison did not complete.', how_to_fix: e?.howToFix || null }
    }
    return { ok: true, res }
  }

  const ensureResult = async () => {
    const { hawa } = get()
    const run = hawa.runRef.current
    if (run.status === 'ok' && run.result) return { ok: true, res: run.result }
    if (run.status === 'loading') {
      await waitFor(() => hawa.runRef.current.status !== 'loading', 45000)
      const r = hawa.runRef.current
      if (r.status === 'ok') return { ok: true, res: r.result }
    }
    return runCompare(hawa.journey)
  }

  const fail = (error, extra = {}) => json({ ok: false, error, ...extra })

  return {
    get_app_context: async () => {
      const { hawa, pathname } = get()
      const run = hawa.runRef.current
      return json({
        current_page: PAGE_NAMES[pathname.replace(/\/$/, '') || '/'] || pathname,
        server: hawa.health.state,
        data_mode: hawa.health.data?.data_mode || null,
        planner_journey: {
          origin: placeLabel(hawa.journey.origin), destination: placeLabel(hawa.journey.destination),
          date: hawa.journey.date, time_ist: hawa.journey.time,
        },
        available_places: hawa.meta.locations?.map((l) => l.name) || FALLBACK_PLACES,
        selected_route: hawa.selectedRoute === 'cleanest' ? 'lowest_exposure' : hawa.selectedRoute,
        route_result:
          run.status === 'ok' ? summarizeResult(run.result)
            : run.status === 'loading' ? 'A route comparison is running now.'
              : run.status === 'error' ? `The last comparison failed: ${run.error?.message}`
                : 'No route has been compared yet. Use plan_route or compare_routes; never describe route numbers before that.',
        settings: getSettings(),
      })
    },

    navigate_to_page: async ({ page } = {}) => {
      const key = String(page || '').toLowerCase().trim()
      if (!PAGES[key]) return fail(`Unknown page "${page}".`, { valid_pages: Object.keys(PAGES) })
      const ok = await go(key)
      return ok ? json({ ok: true, now_showing: key }) : fail(`The ${key} page did not open.`)
    },

    plan_route: async ({ origin, destination, departure_time, leave_in_hours } = {}) => {
      const { hawa } = get()
      const o = parsePlace(origin, hawa.meta)
      const d = parsePlace(destination, hawa.meta)
      if (o.error || d.error) {
        const which = o.error ? 'origin' : 'destination'
        const bad = o.error ? o : d
        return fail(bad.error === 'missing' ? `Ask the user for the ${which}.` : `"${o.error ? origin : destination}" is not a supported ${which}.`,
          { supported_places: bad.candidates || FALLBACK_PLACES, note: 'Pilot corridor: Bandra West to Goregaon West, Mumbai. Coordinates inside the corridor also work.' })
      }
      if (placeLabel(o.place) === placeLabel(d.place)) return fail('Origin and destination are the same place. Ask for a different destination.')
      const when = parseDeparture(departure_time, leave_in_hours) || { ...istNow(0), note: 'now (time not understood)' }
      const journey = { origin: o.place, destination: d.place, date: when.date, time: when.time.slice(0, 5) }
      const out = await runCompare(journey)
      if (!out.ok) return json(out)
      return json({ ok: true, now_showing: 'routes map with both routes', departure_note: when.note, result: summarizeResult(out.res),
        instruction: 'The result is on screen. Summarise it in one or two short sentences; do not call compare again.' })
    },

    compare_routes: async () => {
      const { hawa } = get()
      const out = await runCompare(hawa.journey)
      if (!out.ok) return json(out)
      return json({ ok: true, now_showing: 'routes map', result: summarizeResult(out.res) })
    },

    select_route: async ({ route } = {}) => {
      const key = route === 'lowest_exposure' || route === 'cleanest' || route === 'green' ? 'cleanest' : route === 'fastest' || route === 'red' ? 'fastest' : null
      if (!key) return fail('route must be "fastest" or "lowest_exposure".')
      const out = await ensureResult()
      if (!out.ok) return json(out)
      if (key === 'cleanest' && !out.res.cleanest_route) return fail('The lowest-exposure route is unavailable for this departure (no valid PM2.5 forecast). Only the fastest route exists.')
      get().hawa.setSelectedRoute(key)
      await go('routes')
      return json({ ok: true, selected: route, now_showing: 'routes map with this route highlighted',
        route: routeFacts(key === 'cleanest' ? out.res.cleanest_route : out.res.fastest_route) })
    },

    evaluate_departure: async ({ departure_time, leave_in_hours } = {}) => {
      const { hawa } = get()
      let out
      if (departure_time || typeof leave_in_hours === 'number') {
        const when = parseDeparture(departure_time, leave_in_hours)
        if (!when) return fail(`Could not understand the time "${departure_time}". Ask for a time like "6 pm" or "in 2 hours".`)
        out = await runCompare({ ...hawa.journey, date: when.date, time: when.time.slice(0, 5) })
      } else out = await ensureResult()
      if (!out.ok) return json(out)
      await go('departure')
      return json({ ok: true, now_showing: 'departure planner chart', journey: `${summarizeResult(out.res).origin} to ${summarizeResult(out.res).destination}`, ...departureFacts(out.res) })
    },

    set_departure_time: async ({ departure_time, leave_in_hours } = {}) => {
      const { hawa, pathname } = get()
      const when = parseDeparture(departure_time, leave_in_hours)
      if (!when) return fail(`Could not understand the time "${departure_time}".`)
      const stay = pathname.startsWith('/app/departure') ? 'departure' : 'routes'
      const out = await runCompare({ ...hawa.journey, date: when.date, time: when.time.slice(0, 5) })
      if (!out.ok) return json(out)
      if (stay === 'departure') await go('departure')
      return json({ ok: true, departure: `${when.date} ${when.time} IST (${when.note})`, result: summarizeResult(out.res) })
    },

    swap_direction: async () => {
      const { hawa } = get()
      const j = hawa.journey
      const out = await runCompare({ ...j, origin: j.destination, destination: j.origin })
      if (!out.ok) return json(out)
      return json({ ok: true, result: summarizeResult(out.res) })
    },

    get_route_insights: async ({ show_on_map = true } = {}) => {
      const out = await ensureResult()
      if (!out.ok) return json(out)
      const res = out.res
      if (show_on_map) {
        get().setMapOverlay?.(true)
        await go('routes')
      }
      const mix = (r) => {
        const m = r?.road_class_mix_m || {}
        const tot = Object.values(m).reduce((a, b) => a + b, 0) || 1
        return Object.fromEntries(Object.entries(m).map(([k, v]) => [k, `${Math.round((v / tot) * 100)}%`]))
      }
      return json({
        ok: true,
        now_showing: show_on_map ? 'route coloured by modelled PM2.5' : null,
        fastest_route: { ...routeFacts(res.fastest_route), road_type_share_by_length: mix(res.fastest_route) },
        lowest_exposure_route: res.cleanest_route ? { ...routeFacts(res.cleanest_route), road_type_share_by_length: mix(res.cleanest_route) } : 'unavailable',
        explanation: res.advisory?.explanation || null,
        warnings: (res.quality_warnings || []).slice(0, 4),
        reliability: 'Modelled regional estimate (Open-Meteo CAMS ~45 km grid) adjusted by declared road-type multipliers. Not roadside measurement.',
      })
    },

    explain_result: async () => {
      const out = await ensureResult()
      if (!out.ok) return json(out)
      const a = out.res.advisory || {}
      return json({ ok: true, explanation: a.explanation, source: a.source === 'bedrock' ? 'Amazon Bedrock (validated)' : 'deterministic template', facts: a.facts, comparison_message: out.res.comparison?.message })
    },

    get_forecast_status: async () => {
      try {
        const s = await api.forecastStatus()
        return json({
          ok: true, status: s.status, data_mode: s.data_mode, latest_retrieved_at: s.latest_retrieved_at, data_age_hours: s.data_age_hours,
          forecast_horizon_hours: s.forecast_horizon?.hours ?? null, resolution: s.resolution, anchors: s.anchor_count,
          valid_records: s.valid_records_used, missing_records: s.missing_records, stale_records: s.stale_records, flags: s.flags,
          machine_learning: { decision: s.ml_forecast?.decision, used_for_routes: false, reasons: s.ml_forecast?.reasons, newest_cpcb_observation: s.ml_forecast?.newest_station_observation_utc },
          reliability: 'Regional model estimates, not street sensors. Route exposure uses only the Open-Meteo CAMS forecast.',
        })
      } catch (e) {
        return fail(e?.message || 'Could not read the forecast status.', { how_to_fix: e?.howToFix || null })
      }
    },

    get_benchmark: async ({ show = true } = {}) => {
      try {
        const b = await api.benchmark()
        if (show) {
          await go('insights')
          setTimeout(() => document.getElementById('benchmark')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 300)
        }
        const s = b.summary || {}
        const td = s.time_dependent_evaluation || {}
        return json({
          ok: true, data_mode: b.data_mode, warning: b.warning, pairs: s.pairs_succeeded,
          lower_exposure_share_percent: pct(td.lower_exposure_share), no_meaningful_difference_share_percent: pct(td.no_meaningful_difference_share),
          mean_exposure_change_percent: r1(td.exposure_change_percent?.mean), median_time_penalty_min: r1(s.time_penalty_min?.median),
          latency_ms_p50_p95: [r1(s.latency_ms?.p50), r1(s.latency_ms?.p95)],
          astar_matches_dijkstra: s.dijkstra_verification ? `${s.dijkstra_verification.cleanest_optimal_pairs}/${s.dijkstra_verification.pairs_checked}` : null,
        })
      } catch (e) {
        return fail(e?.status === 404 ? 'No benchmark has been run yet on this server.' : e?.message || 'Could not read the benchmark.', { how_to_fix: e?.howToFix || 'Run it from the insights page.' })
      }
    },

    get_accessibility_settings: async () => json({ ok: true, settings: getSettings() }),

    update_accessibility_settings: async ({ setting, value } = {}) => {
      const v = String(value || '').toLowerCase()
      const on = ['on', 'true', 'yes', 'enable', 'enabled'].includes(v)
      const map = {
        high_contrast: () => ({ highContrast: on }),
        reduce_motion: () => ({ reducedMotion: v === 'system' ? 'system' : on ? 'reduce' : 'allow' }),
        text_size: () => ({ textScale: { normal: 1, large: 1.15, larger: 1.15, largest: 1.3 }[v] ?? (on ? 1.15 : 1) }),
        visual_effects: () => ({ effects: on }),
        hands_free_view: () => ({ handsFree: on }),
        language: () => ({ language: /hing|hindi/.test(v) ? 'hinglish' : 'en' }),
        underline_links: () => ({ underlineLinks: on }),
      }
      if (!map[setting]) return fail(`Unknown setting "${setting}".`, { valid: Object.keys(map) })
      const next = setSettings(map[setting]())
      return json({ ok: true, settings: next })
    },

    save_journey: async () => {
      const { hawa } = get()
      const j = hawa.journey
      hawa.saveJourney(j, `${placeLabel(j.origin)} → ${placeLabel(j.destination)}`)
      return json({ ok: true, saved: `${placeLabel(j.origin)} to ${placeLabel(j.destination)} at ${j.time} IST`, stored: 'this browser only' })
    },

    start_onboarding_tour: async () => {
      get().openTour()
      return json({ ok: true, now_showing: 'onboarding tour' })
    },

    go_back: async () => {
      const before = get().pathname
      get().navigate(-1)
      await waitFor(() => get().pathname !== before, 1500)
      return json({ ok: true, now_showing: PAGE_NAMES[get().pathname.replace(/\/$/, '') || '/'] || get().pathname })
    },
  }
}
