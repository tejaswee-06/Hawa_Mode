import { useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useHawa } from '../lib/journey'
import { useToast } from '../lib/toast'
import { placeLabel } from '../lib/api'
import { VERDICTS, fmtExposure, fmtKm, fmtMin, fmtPct, fmtPctRaw, fmtPm, fmtWhen, num } from '../lib/format'
import { Card, Chip, Empty, ErrorPanel, Loading, PageHead, Provenance, Stagger, Stat } from '../components/app/ui'
import RouteMap, { ROUTE_COLORS } from '../components/app/RouteMap'

const STATUS_TONE = { complete: 'olive', partial: 'gold', unavailable: 'terracotta' }

function RouteCard({ kind, route, selected, onSelect, recommended }) {
  const title = kind === 'fastest' ? 'Fastest route' : 'Lowest estimated exposure'
  if (!route)
    return (
      <Card className="rcard rcard--na" title={title} chip={<Chip tone="terracotta">Unavailable</Chip>}>
        <p>
          No PM2.5 forecast covers this departure time, so the server could not compute a lowest-exposure route. The fastest route is still shown. Try a
          departure within the forecast horizon (see City insights).
        </p>
      </Card>
    )
  return (
    <button
      type="button"
      className={`card rcard rcard--${kind}${selected ? ' is-on' : ''}`}
      onClick={() => onSelect(kind)}
      aria-pressed={selected}
      style={{ '--c': ROUTE_COLORS[kind] }}
    >
      <span className="card__head">
        <span className="card__title">
          <i className={`rcard__swatch rcard__swatch--${kind}`} aria-hidden="true" /> {title}
          <span className="sr-only">{kind === 'fastest' ? ' (dashed red line on the map)' : ' (solid green line on the map)'}</span>
        </span>
        {recommended ? <Chip tone="olive">Recommended</Chip> : <Chip tone={STATUS_TONE[route.exposure_status] || 'sage'}>Exposure {route.exposure_status}</Chip>}
      </span>
      <span className="rcard__stats">
        <Stat label="Travel time" value={fmtMin(route.duration_min)} sub="modelled free-flow" />
        <Stat label="Distance" value={fmtKm(route.distance_km)} />
        <Stat label="Exposure index" value={fmtExposure(route.exposure_index_ug_h_m3)} sub="estimated concentration × time" />
        <Stat label="Mean PM2.5 on route" value={fmtPm(route.mean_pm25_ug_m3)} sub="modelled concentration" />
      </span>
      <span className="rcard__foot">
        Data coverage {fmtPct(route.coverage_time_fraction)} of travel time
        {route.fallback_edges ? ` · ${route.fallback_edges} segment(s) used a fallback value` : ''}
      </span>
    </button>
  )
}

/** Text alternative to the map: every number on the map, readable by screen readers and without colour. */
function RouteTable({ res }) {
  const rows = [
    ['Fastest (dashed red)', res.fastest_route],
    ['Lowest estimated exposure (solid green)', res.cleanest_route],
  ]
  return (
    <details className="details details--inline">
      <summary>Route details as a table</summary>
      <table className="table-sr">
        <caption className="sr-only">Route comparison for the journey shown on the map</caption>
        <thead>
          <tr>
            <th scope="col">Route</th>
            <th scope="col">Time</th>
            <th scope="col">Distance</th>
            <th scope="col">Exposure index</th>
            <th scope="col">Mean PM2.5</th>
            <th scope="col">Data coverage</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, r]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              {r ? (
                <>
                  <td>{fmtMin(r.duration_min)}</td>
                  <td>{fmtKm(r.distance_km)}</td>
                  <td>{fmtExposure(r.exposure_index_ug_h_m3)}</td>
                  <td>{fmtPm(r.mean_pm25_ug_m3)}</td>
                  <td>{fmtPct(r.coverage_time_fraction)}</td>
                </>
              ) : (
                <td colSpan={5}>Unavailable — no valid PM2.5 forecast for this departure</td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}

export default function RoutesPage() {
  const { run, ensureResult, compare, reset, saveJourney, selectedRoute: selected, setSelectedRoute: setSelected, mapOverlay, setMapOverlay } = useHawa()
  const navigate = useNavigate()
  const { push } = useToast()
  const res = run.result

  useEffect(() => {
    ensureResult()
  }, [ensureResult])
  useEffect(() => {
    if (res && selected === 'cleanest' && !res.cleanest_route) setSelected('fastest')
  }, [res, selected, setSelected])

  const actions = (
    <>
      <Link className="abtn abtn--ghost" to="/app">
        Edit journey
      </Link>
      <button
        type="button"
        className="abtn abtn--solid"
        onClick={() => {
          reset()
          navigate('/app')
        }}
      >
        Plan another journey
      </button>
    </>
  )

  if (run.status === 'loading')
    return (
      <div className="page">
        <PageHead eyebrow="Route comparison" title="Comparing" em="routes…" />
        <Loading>Running both A* searches and scoring six departure windows…</Loading>
      </div>
    )
  if (run.status === 'error')
    return (
      <div className="page">
        <PageHead eyebrow="Route comparison" title="We couldn't compare" em="these routes." actions={actions} />
        <ErrorPanel error={run.error} title="Route comparison failed" onRetry={() => compare(run.journey)} />
      </div>
    )
  if (!res)
    return (
      <div className="page">
        <PageHead eyebrow="Route comparison" title="No journey" em="yet." />
        <Empty title="Plan a journey to compare routes">Choose an origin, a destination and a departure time on the planner.</Empty>
      </div>
    )

  const c = res.comparison || {}
  const v = VERDICTS[c.verdict] || { label: c.verdict, tone: 'sage' }
  const env = res.source_metadata?.environment || {}
  const graph = res.source_metadata?.graph || {}
  const rec = res.departure_windows?.recommendation

  return (
    <div className="page">
      <PageHead eyebrow="Route comparison" title="Your route" em="options." actions={actions}>
        {placeLabel(run.journey?.origin) || res.request?.origin?.name} → {placeLabel(run.journey?.destination) || res.request?.destination?.name} · leaving{' '}
        {fmtWhen(res.request?.departure?.local)} IST
      </PageHead>

      {res.data_mode_warning && (
        <div className="banner banner--fixture" role="note">
          <strong>Fixture data.</strong> {res.data_mode_warning}
        </div>
      )}

      <div className="journey-strip" data-tour="routes">
        <span>
          <small>From</small>
          {res.request?.origin?.name || `${num(res.request?.origin?.lat, 4)}, ${num(res.request?.origin?.lon, 4)}`}
          <em>snapped {Math.round(res.request?.origin?.snap_distance_m ?? 0)} m to the road graph</em>
        </span>
        <span>
          <small>To</small>
          {res.request?.destination?.name || `${num(res.request?.destination?.lat, 4)}, ${num(res.request?.destination?.lon, 4)}`}
          <em>snapped {Math.round(res.request?.destination?.snap_distance_m ?? 0)} m</em>
        </span>
        <span>
          <small>Departure</small>
          {fmtWhen(res.request?.departure?.local)} IST
          <em>{res.status === 'partial' ? 'partial result' : 'complete result'}</em>
        </span>
        <span>
          <Provenance mode={res.data_mode} />
          <button
            type="button"
            className="abtn abtn--quiet"
            onClick={() => {
              saveJourney(run.journey, `${placeLabel(run.journey.origin)} → ${placeLabel(run.journey.destination)}`)
              push('Journey saved in this browser.', 'ok')
            }}
          >
            Save journey
          </button>
        </span>
      </div>

      <div className="grid grid--routes">
        <Card className="card--map" title="Route overview" chip={<Chip tone="sage">Real geometry from the server</Chip>}>
          <label className="map-toggle">
            <input type="checkbox" checked={mapOverlay} onChange={(e) => setMapOverlay(e.target.checked)} /> Show modelled PM2.5 along the selected route
          </label>
          <RouteMap result={res} selected={selected} onSelect={setSelected} overlay={mapOverlay} />
          <RouteTable res={res} />
        </Card>
        <Stagger className="rcards">
          <RouteCard kind="fastest" route={res.fastest_route} selected={selected === 'fastest'} onSelect={setSelected} recommended={c.recommended_route === 'fastest'} />
          <RouteCard kind="cleanest" route={res.cleanest_route} selected={selected === 'cleanest'} onSelect={setSelected} recommended={c.recommended_route === 'cleanest'} />
        </Stagger>
      </div>

      <Stagger className="grid grid--3">
        <Card className={`verdict verdict--${v.tone}`} title="Comparison verdict" data-tour="verdict">
          <p className="verdict__label">{v.label}</p>
          <p>{c.message}</p>
          <div className="stats stats--2">
            <Stat label="Exposure difference" value={fmtExposure(c.exposure_difference_ug_h_m3)} sub={c.exposure_reduction_percent != null ? `${fmtPctRaw(c.exposure_reduction_percent)} lower` : null} />
            <Stat label="Extra travel time" value={fmtMin(c.extra_travel_time_min)} sub={c.extra_travel_time_percent != null ? `+${fmtPctRaw(c.extra_travel_time_percent, 0)}` : null} />
            <Stat label="Detour" value={c.detour_m != null ? `${Math.round(c.detour_m)} m` : '—'} sub={c.detour_percent != null ? `${fmtPctRaw(c.detour_percent)}` : null} />
            <Stat label="Uncertainty band" value={fmtPct(c.tolerance_relative)} sub="smaller differences are not claimed" />
          </div>
        </Card>

        <Card title="When to leave" chip={rec?.meaningful ? <Chip tone="olive">Better window found</Chip> : <Chip tone="sage">Leaving now is fine</Chip>}>
          {rec ? (
            <>
              <p className="big-time">{fmtWhen(rec.best_departure?.local, { date: false })}</p>
              <p>{rec.message}</p>
            </>
          ) : (
            <p>Departure windows were not evaluated for this journey.</p>
          )}
          <Link className="abtn abtn--solid" to="/app/departure">
            Compare departure times →
          </Link>
        </Card>

        <Card title="Data coverage & sources">
          <div className="stats stats--2">
            <Stat label="Fastest route coverage" value={fmtPct(res.data_coverage?.fastest_time_fraction)} sub="of travel time" />
            <Stat label="Lowest-exposure coverage" value={fmtPct(res.data_coverage?.cleanest_time_fraction)} sub="of travel time" />
            <Stat label="Air data retrieved" value={fmtWhen(env.retrieved_at_max)} sub={(env.sources || []).join(', ')} />
            <Stat label="Model resolution" value={`~${env.resolution?.spatial_km_approx ?? 45} km`} sub={`${env.distinct_model_cells ?? '—'} model cell(s)`} />
          </div>
          <p className="muted small">{res.data_coverage?.definition}</p>
        </Card>
      </Stagger>

      {res.advisory?.explanation && (
        <Card
          title="In plain words"
          className="advisory"
          chip={<Chip tone={res.advisory.source === 'bedrock' ? 'olive' : 'sage'}>{res.advisory.source === 'bedrock' ? 'Amazon Bedrock · validated' : 'Deterministic explanation'}</Chip>}
        >
          <p className="advisory__text">{res.advisory.explanation}</p>
          <p className="muted small">{res.advisory.grounding || 'Built only from the numbers computed above.'}</p>
        </Card>
      )}

      {res.quality_warnings?.length > 0 && (
        <Card title="Quality warnings" className="card--warn">
          <ul className="warnings">
            {res.quality_warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid grid--2">
        <details className="card details">
          <summary>About this estimate</summary>
          <ul className="assumptions">
            {(res.assumptions || []).map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </details>
        <details className="card details">
          <summary>Road graph & search details</summary>
          <dl className="dl">
            <dt>Graph</dt>
            <dd>
              {graph.source} · version {graph.graph_version} · {graph.n_nodes} nodes / {graph.n_edges} edges
            </dd>
            <dt>Fastest A*</dt>
            <dd>
              {res.fastest_route?.search?.explored_nodes} nodes explored · {num(res.fastest_route?.search?.runtime_ms, 1)} ms
            </dd>
            {res.cleanest_route && (
              <>
                <dt>Lowest-exposure A*</dt>
                <dd>
                  {res.cleanest_route.search?.explored_nodes} nodes explored · {num(res.cleanest_route.search?.runtime_ms, 1)} ms
                </dd>
              </>
            )}
            <dt>Total server time</dt>
            <dd>{num(res.engine?.total_runtime_ms, 1)} ms</dd>
            <dt>Attribution</dt>
            <dd>{graph.attribution}</dd>
          </dl>
        </details>
      </div>
    </div>
  )
}
