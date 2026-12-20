/**
 * Central Hawa Mode API client. Every component talks to the backend through this file.
 *
 * - One base URL (src/config.js → API_BASE), never hardcoded in components.
 * - Timeouts via AbortController.
 * - Errors are normalised into ApiError with the backend's `error` / `how_to_fix` text,
 *   FastAPI 422 validation messages, or an "offline" kind when the server cannot be reached.
 * - Nothing here ever substitutes fake data for a failed request.
 */
import { API_BASE } from '../config'

export class ApiError extends Error {
  constructor(message, { status = 0, howToFix = null, detail = null, kind = 'http' } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.howToFix = howToFix
    this.detail = detail
    this.kind = kind // 'http' | 'offline' | 'timeout' | 'validation'
  }
}

async function request(path, { method = 'GET', body, timeout = 20000, signal } = {}) {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort('timeout'), timeout)
  const onAbort = () => ctrl.abort('cancelled')
  signal?.addEventListener('abort', onAbort)
  let res
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers: body ? { 'content-type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    })
  } catch (err) {
    if (ctrl.signal.aborted && ctrl.signal.reason === 'timeout')
      throw new ApiError('The Hawa Mode server took too long to answer.', { kind: 'timeout', howToFix: 'Try again in a moment.' })
    if (ctrl.signal.aborted) throw err
    throw new ApiError('Cannot reach the Hawa Mode server.', {
      kind: 'offline',
      howToFix: 'Start it with START_HAWA_MODE.bat (or check that it is still running), then try again.',
    })
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }

  let data = null
  const text = await res.text()
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = null
  }
  if (!res.ok) {
    if (Array.isArray(data?.detail)) {
      // FastAPI / pydantic validation errors
      const msgs = data.detail.map((d) => `${(d.loc || []).slice(1).join('.') || 'request'}: ${String(d.msg).replace(/^Value error, /, '')}`)
      throw new ApiError(msgs.join(' · '), { status: res.status, kind: 'validation', detail: data.detail })
    }
    throw new ApiError(data?.error || `The server answered HTTP ${res.status}.`, {
      status: res.status,
      howToFix: data?.how_to_fix || null,
      detail: data?.detail ?? null,
    })
  }
  return data
}

export const api = {
  health: (o) => request('/health', { timeout: 6000, ...o }),
  locations: (o) => request('/locations', o),
  graphStatus: (o) => request('/graph/status', o),
  forecastStatus: (o) => request('/forecast/status', o),
  forecastSeries: (hoursBack = 6, hoursAhead = 24, o) => request(`/forecast/series?hours_back=${hoursBack}&hours_ahead=${hoursAhead}`, o),
  benchmark: (o) => request('/benchmark', o),
  runBenchmark: (pairs = 30, o) => request(`/benchmark/run?pairs=${pairs}`, { method: 'POST', timeout: 180000, ...o }),
  ingest: (o) => request('/ingest/run', { method: 'POST', timeout: 90000, ...o }),
  compare: (body, o) => request('/route/compare', { method: 'POST', body, timeout: 45000, ...o }),
  voiceStatus: (o) => request('/voice/status', { timeout: 6000, ...o }),
  voiceSignedUrl: (o) => request('/voice/signed-url', { timeout: 15000, ...o }),
  feedback: (body, o) => request('/feedback', { method: 'POST', body, ...o }),
  forecastModel: (o) => request('/forecast/model', o),
  forecastStations: (o) => request('/forecast/stations', o),
  forecastEvaluation: (o) => request('/forecast/evaluation', o),
  transparency: (o) => request('/transparency', o),
  advisoryStatus: (o) => request('/advisory/status', o),
}

/* ----------------------------------------------------------------------------- requests */

/** Mumbai local time → ISO-8601 with the +05:30 offset the backend expects. */
export function istTimestamp(date, time) {
  return `${date}T${time}:00+05:30`
}

/** Today's date and the next full hour, in Mumbai time (IST), for form defaults. */
export function istNow(offsetHours = 0) {
  const now = new Date(Date.now() + offsetHours * 3600e3)
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Kolkata',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    })
      .formatToParts(now)
      .map((p) => [p.type, p.value])
  )
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` }
}

/**
 * A place in the planner form: { kind: 'named', name } or { kind: 'coords', lat, lon }.
 * Returns the backend's location object.
 */
export function toApiPoint(p) {
  if (p.kind === 'coords') return { lat: Number(p.lat), lon: Number(p.lon) }
  return { name: p.name }
}

export function placeLabel(p) {
  if (!p) return ''
  if (p.kind === 'coords') return `${Number(p.lat).toFixed(4)}, ${Number(p.lon).toFixed(4)}`
  return p.name
}

/** Client-side validation before anything is sent. Returns { field: message }. */
export function validateJourney(j, { bbox } = {}) {
  const errors = {}
  for (const key of ['origin', 'destination']) {
    const p = j[key]
    if (!p) {
      errors[key] = 'Choose a location.'
      continue
    }
    if (p.kind === 'named' && !p.name) errors[key] = 'Choose a location.'
    if (p.kind === 'coords') {
      const lat = Number(p.lat)
      const lon = Number(p.lon)
      if (p.lat === '' || p.lon === '' || !Number.isFinite(lat) || !Number.isFinite(lon)) errors[key] = 'Enter latitude and longitude as numbers.'
      else if (lat < -90 || lat > 90 || lon < -180 || lon > 180) errors[key] = 'Latitude must be −90…90 and longitude −180…180.'
      else if (bbox && (lat < bbox.min_lat - 0.01 || lat > bbox.max_lat + 0.01 || lon < bbox.min_lon - 0.01 || lon > bbox.max_lon + 0.01))
        errors[key] = `Outside the supported corridor (lat ${bbox.min_lat}–${bbox.max_lat}, lon ${bbox.min_lon}–${bbox.max_lon}).`
    }
  }
  if (!errors.origin && !errors.destination && placeLabel(j.origin) === placeLabel(j.destination))
    errors.destination = 'Origin and destination must be different.'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(j.date || '')) errors.date = 'Choose a departure date.'
  if (!/^\d{2}:\d{2}$/.test(j.time || '')) errors.time = 'Choose a departure time.'
  return errors
}

export function compareBody(j) {
  return {
    origin: toApiPoint(j.origin),
    destination: toApiPoint(j.destination),
    departure_time: istTimestamp(j.date, j.time),
    mode: 'drive',
    include_departure_windows: true,
    include_segments: true, // per-segment PM2.5 for the map overlay and the voice assistant
    include_advisory: true,
  }
}
