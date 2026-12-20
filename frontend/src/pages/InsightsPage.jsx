import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { useToast } from '../lib/toast'
import { fmtAge, fmtPct, fmtTime, fmtWhen, num } from '../lib/format'
import { Card, Chip, ErrorPanel, Loading, PageHead, Provenance, Spinner, Stagger, Stat } from '../components/app/ui'

const W = 820
const H = 280
const P = { l: 52, r: 16, t: 20, b: 40 }

function SeriesChart({ series }) {
  const ref = useRef(null)
  const pts = series.points
  useScene(
    ref,
    ({ q }) => {
      gsap.fromTo(q('.ser-line'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.6, ease: 'power2.inOut' })
      gsap.fromTo(q('.ser-band'), { opacity: 0 }, { opacity: 1, duration: 1, delay: 0.6 })
    },
    [series]
  )
  if (pts.length < 2) return <p className="muted">Not enough hourly values in the store to draw a trend yet.</p>
  const t0 = new Date(pts[0].valid_time_utc).getTime()
  const t1 = new Date(pts[pts.length - 1].valid_time_utc).getTime()
  const max = Math.max(...pts.map((p) => p.max_pm25_ug_m3)) * 1.12
  const x = (p) => P.l + ((new Date(p.valid_time_utc).getTime() - t0) / Math.max(1, t1 - t0)) * (W - P.l - P.r)
  const y = (v) => P.t + (1 - v / max) * (H - P.t - P.b)
  const line = pts.map((p) => `${x(p).toFixed(1)},${y(p.mean_pm25_ug_m3).toFixed(1)}`).join(' ')
  const band = `${pts.map((p) => `${x(p).toFixed(1)},${y(p.max_pm25_ug_m3).toFixed(1)}`).join(' ')} ${[...pts]
    .reverse()
    .map((p) => `${x(p).toFixed(1)},${y(p.min_pm25_ug_m3).toFixed(1)}`)
    .join(' ')}`
  const nowIdx = pts.findIndex((p) => !p.is_past)
  const nowX = nowIdx > 0 ? x(pts[nowIdx]) : null
  const step = Math.ceil(pts.length / 8)
  return (
    <svg ref={ref} className="schart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Modelled corridor PM2.5 by hour">
      {[0, 0.25, 0.5, 0.75, 1].map((f) => (
        <g key={f}>
          <line className="dc-grid" x1={P.l} x2={W - P.r} y1={y(f * max)} y2={y(f * max)} />
          <text className="dc-axis" x={P.l - 8} y={y(f * max) + 4} textAnchor="end">
            {(f * max).toFixed(0)}
          </text>
        </g>
      ))}
      <text className="dc-unit" x={P.l - 8} y={12} textAnchor="end">
        µg/m³
      </text>
      {nowX && (
        <g>
          <rect className="ser-future" x={nowX} y={P.t} width={W - P.r - nowX} height={H - P.t - P.b} />
          <text className="ser-now" x={nowX + 6} y={P.t + 14}>
            forecast →
          </text>
        </g>
      )}
      <polygon className="ser-band" points={band} />
      <polyline className="ser-line" points={line} />
      {pts.map(
        (p, i) =>
          i % step === 0 && (
            <text key={p.valid_time_utc} className="dc-x" x={x(p)} y={H - P.b + 22} textAnchor="middle">
              {fmtTime(p.valid_time_utc)}
            </text>
          )
      )}
    </svg>
  )
}

function useLoad(fn) {
  const [s, set] = useState({ loading: true })
  const load = useCallback(async () => {
    set((p) => ({ ...p, loading: true, error: null }))
    try {
      set({ data: await fn() })
    } catch (error) {
      set({ error })
    }
  }, [fn])
  useEffect(() => {
    load()
  }, [load])
  return [s, load]
}

const loadStatus = () => api.forecastStatus()
const loadSeries = () => api.forecastSeries(12, 48)
const loadBench = () => api.benchmark()
const loadModel = () => Promise.all([api.forecastModel(), api.forecastEvaluation().catch(() => null)])

/** Histogram of per-pair exposure change, with a text summary for screen readers. */
function ChangeHistogram({ values, tolerance = 10 }) {
  if (!values?.length) return null
  const lo = Math.min(-tolerance, ...values)
  const hi = Math.max(tolerance, ...values)
  const bins = 16
  const w = (hi - lo) / bins || 1
  const counts = Array.from({ length: bins }, () => 0)
  values.forEach((v) => (counts[Math.min(bins - 1, Math.floor((v - lo) / w))] += 1))
  const max = Math.max(...counts)
  const W = 640
  const H = 160
  const bw = W / bins
  const x0 = ((-tolerance - lo) / (hi - lo)) * W
  const x1 = ((tolerance - lo) / (hi - lo)) * W
  const lower = values.filter((v) => v > tolerance).length
  return (
    <figure className="hist">
      <svg viewBox={`0 0 ${W} ${H + 24}`} role="img" aria-label={`Exposure change across ${values.length} origin–destination pairs. ${lower} pairs have a lowest-exposure route more than ${tolerance}% lower than the fastest route.`}>
        <rect x={x0} y={0} width={x1 - x0} height={H} fill="currentColor" opacity="0.08" />
        {counts.map((c, i) => (
          <rect key={i} x={i * bw + 2} y={H - (c / max) * H} width={bw - 4} height={(c / max) * H} rx="4" fill="var(--olive)" />
        ))}
        <text x={0} y={H + 18} fontSize="12" fill="currentColor">{lo.toFixed(0)}%</text>
        <text x={W} y={H + 18} fontSize="12" fill="currentColor" textAnchor="end">{hi.toFixed(0)}% lower</text>
      </svg>
      <figcaption className="muted small">
        Each bar counts OD pairs by how much lower the lowest-exposure route is than the fastest (time-dependent index). The shaded band is the ±{tolerance}% “no meaningful difference” zone.
      </figcaption>
    </figure>
  )
}

function ForecastIntelligence() {
  const [st, reload] = useLoad(loadModel)
  if (st.loading) return <Loading>Reading the forecasting model status…</Loading>
  if (st.error) return <ErrorPanel error={st.error} onRetry={reload} />
  const [m, ev] = st.data
  const horizons = (ev?.metrics_by_horizon || []).filter((r) => r.model === 'persistence' || r.model === m.model?.model_name)
  const byH = {}
  horizons.forEach((r) => ((byH[r.horizon_h] ||= {})[r.model === 'persistence' ? 'p' : 'm'] = Number(r.test_mae)))
  const tone = m.live_station_forecast_allowed ? 'olive' : m.decision === 'persistence_baseline' ? 'gold' : 'terracotta'
  const label = { ml_station_forecast: 'ML station forecast live', persistence_baseline: 'Persistence fallback', unavailable_stale_inputs: 'Not used live — inputs stale' }[m.decision] || m.decision
  return (
    <div className="mlcard">
      <div className="env__top">
        <Chip tone={tone}>{label}</Chip>
        <Chip tone="sage">Never used for route exposure</Chip>
      </div>
      <div className="stats stats--4">
        <Stat label="Model" value={m.model?.model_name ? m.model.model_name.replace(/_/g, ' ') : 'none'} sub={m.model?.promoted ? 'passed all promotion gates' : 'not promoted'} />
        <Stat label="Trained on" value="CPCB CAAQM" sub={`${m.stations_known} Mumbai stations · history to ${m.model?.training_data_period_ist?.last_origin?.slice(0, 10) || '—'}`} />
        <Stat label="Newest observation" value={m.newest_station_observation_utc ? fmtWhen(m.newest_station_observation_utc) : '—'} sub={m.newest_station_observation_age_hours != null ? `${Math.round(m.newest_station_observation_age_hours / 24)} days old` : null} />
        <Stat label="Fresh stations" value={`${m.stations_with_fresh_history} / ${m.stations_known}`} sub="need an observation ≤ 6 h old" />
      </div>
      <ul className="warnings">
        {m.reasons.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
      {Object.keys(byH).length > 0 && (
        <table className="table-sr">
          <caption>Historical backtest: mean absolute error (µg/m³), lower is better</caption>
          <thead>
            <tr>
              <th scope="col">Horizon</th>
              <th scope="col">Persistence</th>
              <th scope="col">Model</th>
              <th scope="col">Gain</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(byH).map(([h, v]) => (
              <tr key={h}>
                <th scope="row">+{h} h</th>
                <td>{v.p?.toFixed(2)}</td>
                <td>{v.m?.toFixed(2)}</td>
                <td>{v.p && v.m ? `${(((v.p - v.m) / v.p) * 100).toFixed(1)}%` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="muted small">{m.historical_evaluation_note}</p>
    </div>
  )
}

export default function InsightsPage() {
  const [status, reloadStatus] = useLoad(loadStatus)
  const [series, reloadSeries] = useLoad(loadSeries)
  const [bench, reloadBench] = useLoad(loadBench)
  const [busy, setBusy] = useState(null)
  const { push } = useToast()

  const refresh = async () => {
    setBusy('ingest')
    try {
      const r = await api.ingest()
      push(r.status === 'ok' ? `Data refreshed: ${r.records ?? 0} records.` : `Refresh finished with status “${r.status}”.`, r.status === 'ok' ? 'ok' : 'warn')
      reloadStatus()
      reloadSeries()
    } catch (e) {
      push(`Refresh failed: ${e.message}`, 'error')
    }
    setBusy(null)
  }
  const runBench = async () => {
    setBusy('bench')
    try {
      await api.runBenchmark(30)
      push('Benchmark finished.', 'ok')
      reloadBench()
    } catch (e) {
      push(`Benchmark failed: ${e.message}`, 'error')
    }
    setBusy(null)
  }

  const s = status.data
  const b = bench.data
  return (
    <div className="page">
      <PageHead
        eyebrow="City insights"
        title="Understand"
        em="the air around you."
        actions={
          <button type="button" className="abtn abtn--ghost" onClick={refresh} disabled={!!busy}>
            {busy === 'ingest' ? <Spinner /> : null} Refresh environmental data
          </button>
        }
      >
        Everything here comes from the Hawa Mode server: the stored Open-Meteo / CAMS model data for the pilot corridor and the routing benchmark. It is a
        regional model (~45 km grid), not street-level monitoring.
      </PageHead>

      <ul className="kinds" aria-label="Data labels used on this page">
        <li>
          <Chip tone="olive">Live · model estimate</Chip> Open-Meteo / CAMS values fetched by the server
        </li>
        <li>
          <Chip tone="terracotta">Fixture · synthetic</Chip> demo data, not Mumbai
        </li>
        <li>
          <Chip tone="sage">Missing</Chip> no value; never replaced by zero
        </li>
      </ul>

      {status.loading ? (
        <Loading>Reading forecast status…</Loading>
      ) : status.error ? (
        <ErrorPanel error={status.error} onRetry={reloadStatus} />
      ) : (
        <Stagger className="grid grid--4">
          <Card title="Forecast status" chip={<Provenance mode={s.data_mode} />}>
            <p className={`big-status big-status--${s.status}`}>{s.status === 'ok' ? 'Data available' : s.status === 'stale' ? 'Stale' : 'No data'}</p>
            <p className="muted small">Fresh for {s.stale_after_hours} h after retrieval.</p>
          </Card>
          <Card title="Latest retrieval">
            <Stat label={fmtAge(s.data_age_hours)} value={s.latest_retrieved_at ? fmtWhen(s.latest_retrieved_at) : 'Never'} sub={(s.sources || []).join(', ') || 'no source yet'} />
          </Card>
          <Card title="Forecast horizon">
            <Stat
              label={s.forecast_horizon?.hours != null ? `${Math.round(s.forecast_horizon.hours)} hours` : '—'}
              value={s.forecast_horizon?.start_utc ? `${fmtWhen(s.forecast_horizon.start_utc)}` : '—'}
              sub={s.forecast_horizon?.end_utc ? `to ${fmtWhen(s.forecast_horizon.end_utc)}` : null}
            />
          </Card>
          <Card title="Model resolution">
            <Stat label="spatial" value={`~${s.resolution?.spatial_km_approx} km`} sub={`${s.resolution?.temporal} · ${s.distinct_model_cells} distinct cell(s)`} />
          </Card>
        </Stagger>
      )}

      <Card
        title="Corridor PM2.5 by hour"
        chip={series.data ? <Chip tone={series.data.is_synthetic ? 'terracotta' : 'olive'}>{series.data.is_synthetic ? 'Fixture · synthetic' : 'Model estimate'}</Chip> : null}
      >
        {series.loading ? (
          <Loading>Loading hourly values…</Loading>
        ) : series.error ? (
          <ErrorPanel error={series.error} onRetry={reloadSeries} />
        ) : (
          <>
            <SeriesChart series={series.data} />
            <p className="muted small">
              Line: hourly mean over corridor anchors with a valid value. Band: lowest to highest anchor. {series.data.note}
            </p>
          </>
        )}
      </Card>

      {s && (
        <div className="grid grid--2">
          <Card title="Anchors along the corridor" chip={<Chip tone="sage">{s.anchor_count} anchors</Chip>}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Anchor</th>
                  <th>Lat, lon</th>
                  <th>Records</th>
                  <th>Valid</th>
                  <th>Missing</th>
                </tr>
              </thead>
              <tbody>
                {s.anchors.map((a) => (
                  <tr key={a.anchor_id}>
                    <td>{a.anchor_id}</td>
                    <td>
                      {num(a.latitude, 4)}, {num(a.longitude, 4)}
                    </td>
                    <td>{a.records}</td>
                    <td>
                      <span className="mini-bar">
                        <i style={{ width: `${a.records ? (a.valid / a.records) * 100 : 0}%` }} />
                      </span>{' '}
                      {a.valid}
                    </td>
                    <td>{a.missing + (a.invalid || 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted small">
              {s.valid_records_used} valid records used · {s.missing_records} missing · {s.invalid_records} invalid · {s.stale_records} stale (excluded).
            </p>
          </Card>
          <Card title="Data pipeline">
            <dl className="dl">
              <dt>Flags</dt>
              <dd>{(s.flags || []).join(', ') || 'none'}</dd>
              <dt>Storage</dt>
              <dd>
                {s.storage?.backend} · {s.storage?.snapshots}
              </dd>
              <dt>Refresh</dt>
              <dd>{s.how_to_refresh}</dd>
            </dl>
            <h3 className="sub-h">Last ingestion runs</h3>
            {s.last_ingestion_runs?.length ? (
              <ul className="runs">
                {s.last_ingestion_runs.map((r) => (
                  <li key={r.run_id}>
                    <Chip tone={r.status === 'ok' ? 'olive' : 'terracotta'}>{r.status}</Chip> {fmtWhen(r.created_at)} · {r.records ?? 0} records{r.fixture ? ' · fixture' : ''}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">No ingestion has run yet.</p>
            )}
            {s.data_mode_warning && <p className="warn-text">{s.data_mode_warning}</p>}
          </Card>
        </div>
      )}

      <Card title="Forecast intelligence (CPCB-trained model)" id="forecast-ml">
        <ForecastIntelligence />
      </Card>

      <Card
        id="benchmark"
        title="Routing benchmark"
        chip={b ? <Chip tone={b.is_fixture ? 'terracotta' : 'olive'}>{b.is_fixture ? 'Fixture benchmark' : 'Live graph'}</Chip> : null}
      >
        {bench.loading ? (
          <Loading>Loading benchmark…</Loading>
        ) : bench.error ? (
          bench.error.status === 404 ? (
            <div className="state state--empty">
              <strong>No benchmark has been run for this data mode yet.</strong>
              <p>The benchmark compares the fastest and lowest-exposure routes over random origin–destination pairs in the corridor.</p>
              <button type="button" className="abtn abtn--solid" onClick={runBench} disabled={!!busy}>
                {busy === 'bench' ? <Spinner /> : null} Run a 30-pair benchmark now
              </button>
            </div>
          ) : (
            <ErrorPanel error={bench.error} onRetry={reloadBench} />
          )
        ) : (
          <>
            {b.warning && <p className="warn-text">{b.warning}</p>}
            <div className="stats stats--4">
              <Stat label="Pairs succeeded" value={`${b.summary.pairs_succeeded} / ${b.summary.pairs_sampled}`} sub={`failure rate ${fmtPct(b.summary.failure_rate)}`} />
              <Stat
                label="Median exposure change"
                value={`${num(b.summary.time_dependent_evaluation?.exposure_change_percent?.median)}%`}
                sub="lowest-exposure vs fastest, time-dependent"
              />
              <Stat label="Median time penalty" value={`${num(b.summary.time_penalty_min?.median)} min`} sub={`p95 ${num(b.summary.time_penalty_min?.p95)} min`} />
              <Stat label="Same route" value={fmtPct(b.summary.same_route_share)} sub={`no meaningful difference ${fmtPct(b.summary.time_dependent_evaluation?.no_meaningful_difference_share)}`} />
              <Stat label="Lower-exposure share" value={fmtPct(b.summary.time_dependent_evaluation?.lower_exposure_share)} sub="Green strictly lower than Red" />
              <Stat label="Engine latency" value={`${num(b.summary.latency_ms?.p50)} ms`} sub={`p95 ${num(b.summary.latency_ms?.p95)} ms · cached data`} />
              <Stat
                label="A* = Dijkstra"
                value={b.summary.dijkstra_verification ? `${b.summary.dijkstra_verification.cleanest_optimal_pairs}/${b.summary.dijkstra_verification.pairs_checked}` : '—'}
                sub="optimal cost verified per pair"
              />
              <Stat label="A* nodes explored" value={num(b.summary.astar_explored_nodes?.cleanest?.median, 0)} sub={`median, lowest-exposure · Dijkstra ${num(b.summary.dijkstra_verification?.dijkstra_explored_nodes?.cleanest?.median, 0)}`} />
            </div>
            <ChangeHistogram values={b.chart_series?.exposure_change_percent} tolerance={Math.round((b.config?.tolerance_relative ?? 0.1) * 100)} />
            <p className="muted small">
              Run {fmtWhen(b.started_at || b.config?.departure_utc)} · seed {b.config?.seed} · graph {b.config?.graph_source}.
            </p>
          </>
        )}
      </Card>
    </div>
  )
}
