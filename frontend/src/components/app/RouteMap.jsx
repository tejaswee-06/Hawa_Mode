import { useEffect, useMemo, useRef } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { useSettings } from '../../lib/settings'

// Masterplan: Fastest = red, lowest estimated exposure = green. Colour is never the only cue:
// the fastest line is dashed, every line and marker is labelled, and a text table sits under the map.
export const ROUTE_COLORS = { fastest: '#c4412f', cleanest: '#2f8a4e' }
const HC_COLORS = { fastest: '#a3170a', cleanest: '#0b6a2a' }
const FASTEST_DASH = '12 9'

/** Sequential scale for modelled PM2.5 on a segment (µg/m³), relative to the route's own range. */
export function pmColor(v, lo, hi) {
  if (v == null) return '#8a8a8a'
  const f = hi > lo ? Math.min(1, Math.max(0, (v - lo) / (hi - lo))) : 0.5
  const stops = [[76, 140, 74], [197, 166, 106], [185, 111, 88], [122, 47, 29]]
  const x = f * (stops.length - 1)
  const i = Math.min(stops.length - 2, Math.floor(x))
  const t = x - i
  const c = stops[i].map((a, k) => Math.round(a + (stops[i + 1][k] - a) * t))
  return `rgb(${c.join(',')})`
}

function FitBounds({ positions }) {
  const map = useMap()
  useEffect(() => {
    if (positions.length > 1) map.fitBounds(positions, { padding: [36, 36] })
  }, [map, positions])
  return null
}

/** Draws the line in on first render (respects reduced motion). */
function AnimatedLine({ positions, color, weight, opacity, dash, label, onClick }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current?.getElement?.()
    if (!el || document.documentElement.dataset.motion === 'reduce' || dash) return
    const len = el.getTotalLength?.() || 0
    if (!len) return
    el.style.strokeDasharray = `${len}`
    el.style.strokeDashoffset = `${len}`
    el.getBoundingClientRect()
    el.style.transition = 'stroke-dashoffset 1.4s cubic-bezier(.16,1,.3,1)'
    el.style.strokeDashoffset = '0'
    const t = setTimeout(() => {
      el.style.strokeDasharray = ''
      el.style.transition = ''
    }, 1500)
    return () => clearTimeout(t)
  }, [positions, dash])
  return (
    <Polyline
      ref={ref}
      positions={positions}
      pathOptions={{ color, weight, opacity, dashArray: dash, lineCap: 'round', lineJoin: 'round' }}
      eventHandlers={{ click: onClick }}
    >
      <Tooltip sticky>{label}</Tooltip>
    </Polyline>
  )
}

export default function RouteMap({ result, selected, onSelect, overlay = false }) {
  const { highContrast } = useSettings()
  const colors = highContrast ? HC_COLORS : ROUTE_COLORS
  const fast = result.fastest_route?.leaflet_positions || []
  const clean = result.cleanest_route?.leaflet_positions || []
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const all = useMemo(() => [...fast, ...clean], [result])
  const o = result.request?.origin
  const d = result.request?.destination
  const same = result.comparison?.same_route
  const start = fast[0] || (o && [o.lat, o.lon])
  const end = fast[fast.length - 1] || (d && [d.lat, d.lon])

  const overlayRoute = selected === 'cleanest' && result.cleanest_route ? result.cleanest_route : result.fastest_route
  const segs = overlay ? (overlayRoute?.segments || []).filter((s) => s.positions?.length > 1) : []
  const pmVals = segs.map((s) => s.pm25_edge_ug_m3).filter((v) => typeof v === 'number')
  const lo = pmVals.length ? Math.min(...pmVals) : 0
  const hi = pmVals.length ? Math.max(...pmVals) : 1

  const line = (key) => ({ weight: selected === key ? 7 : 4, opacity: overlay ? 0.25 : selected && selected !== key ? 0.45 : 0.95 })

  return (
    <div className="rmap">
      <MapContainer
        center={start || [19.11, 72.837]}
        zoom={13}
        scrollWheelZoom={false}
        className="rmap__map"
        aria-label="Route map. The same information is in the text table below the map."
        keyboard
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {fast.length > 1 && (
          <AnimatedLine positions={fast} color={colors.fastest} {...line('fastest')} dash={FASTEST_DASH} label="Fastest route (dashed red)" onClick={() => onSelect?.('fastest')} />
        )}
        {clean.length > 1 && (
          <AnimatedLine
            positions={clean}
            color={colors.cleanest}
            {...line('cleanest')}
            dash={same ? '2 10' : undefined}
            label="Lowest estimated exposure route (solid green)"
            onClick={() => onSelect?.('cleanest')}
          />
        )}
        {segs.map((s) => (
          <Polyline key={s.edge_id} positions={s.positions} pathOptions={{ color: pmColor(s.pm25_edge_ug_m3, lo, hi), weight: 8, opacity: 0.95, lineCap: 'round' }}>
            <Tooltip sticky>
              {s.road_name || s.road_class}: {s.pm25_edge_ug_m3 == null ? 'no data' : `${s.pm25_edge_ug_m3.toFixed(1)} µg/m³ modelled`} · ×{s.road_multiplier} road-type multiplier
            </Tooltip>
          </Polyline>
        ))}
        {start && (
          <CircleMarker center={start} radius={9} pathOptions={{ color: '#34432e', weight: 3, fillColor: '#f3efe4', fillOpacity: 1 }}>
            <Tooltip permanent direction="top" offset={[0, -8]} className="rmap__tip">
              {o?.name || 'Origin'}
            </Tooltip>
          </CircleMarker>
        )}
        {end && (
          <CircleMarker center={end} radius={9} pathOptions={{ color: '#34432e', weight: 3, fillColor: '#c5a66a', fillOpacity: 1 }}>
            <Tooltip permanent direction="top" offset={[0, -8]} className="rmap__tip">
              {d?.name || 'Destination'}
            </Tooltip>
          </CircleMarker>
        )}
        <FitBounds positions={all} />
      </MapContainer>
      <ul className="rmap__legend" aria-label="Map legend">
        <li>
          <i className="is-fastest" /> Fastest (dashed)
        </li>
        <li>
          <i className="is-clean" /> Lowest estimated exposure (solid){same ? ' — same path' : ''}
        </li>
        {!clean.length && <li className="muted">Lowest-exposure route unavailable</li>}
        {overlay && (
          <li className="pmscale">
            <span>{lo.toFixed(0)}</span>
            <span className="pmscale__bar" aria-hidden="true" />
            <span>{hi.toFixed(0)} µg/m³ modelled PM2.5 on the {selected === 'cleanest' ? 'lowest-exposure' : 'fastest'} route</span>
          </li>
        )}
      </ul>
    </div>
  )
}
