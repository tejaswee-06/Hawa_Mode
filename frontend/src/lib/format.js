/** Formatting helpers. Units always travel with the number. */
const n = (v) => typeof v === 'number' && Number.isFinite(v)

export const fmtMin = (v) => (n(v) ? `${Math.round(v)} min` : '—')
export const fmtKm = (v) => (n(v) ? `${v.toFixed(v < 10 ? 2 : 1)} km` : '—')
export const fmtExposure = (v) => (n(v) ? `${v.toFixed(1)} µg·h/m³` : 'Unavailable')
export const fmtPm = (v) => (n(v) ? `${v.toFixed(1)} µg/m³` : '—')
export const fmtPct = (v, digits = 0) => (n(v) ? `${(v * 100).toFixed(digits)}%` : '—')
export const fmtPctRaw = (v, digits = 1) => (n(v) ? `${v.toFixed(digits)}%` : '—')
export const num = (v, digits = 1) => (n(v) ? v.toFixed(digits) : '—')

/** "2026-12-20T17:00+05:30" or a UTC "…Z" timestamp → "Sun 20 Dec, 5:00 pm" in Mumbai time. */
export function fmtWhen(iso, { date = true } = {}) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    ...(date ? { weekday: 'short', day: 'numeric', month: 'short' } : {}),
    hour: 'numeric',
    minute: '2-digit',
  }).format(d)
}

export const fmtTime = (iso) => fmtWhen(iso, { date: false })

export function fmtAge(hours) {
  if (!n(hours)) return '—'
  if (hours < 1 / 60) return 'just now'
  if (hours < 1) return `${Math.round(hours * 60)} min ago`
  if (hours < 48) return `${hours.toFixed(1)} h ago`
  return `${Math.round(hours / 24)} days ago`
}

export const VERDICTS = {
  lower_exposure_route_found: { label: 'Lower-exposure route found', tone: 'olive' },
  no_meaningful_difference: { label: 'No meaningful difference', tone: 'gold' },
  same_route: { label: 'Both objectives give the same route', tone: 'sage' },
  cleanest_not_lower_when_time_dependent: { label: 'Routes are equivalent', tone: 'gold' },
  cleanest_unavailable: { label: 'Lowest-exposure route unavailable', tone: 'terracotta' },
}
