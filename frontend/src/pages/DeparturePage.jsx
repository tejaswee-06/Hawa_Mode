import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useHawa } from '../lib/journey'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { fmtExposure, fmtMin, fmtPct, fmtPctRaw, fmtTime, fmtWhen } from '../lib/format'
import { Card, Chip, Empty, ErrorPanel, Loading, PageHead, Provenance, Spinner, Stagger, Stat } from '../components/app/ui'

const W = 760
const H = 300
const PAD = { l: 58, r: 18, t: 26, b: 52 }

function WindowsChart({ candidates, objective, bestOffset, selected, onSelect }) {
  const ref = useRef(null)
  const key = objective === 'cleanest' ? 'cleanest_exposure_ug_h_m3' : 'fastest_exposure_ug_h_m3'
  const vals = candidates.map((c) => (typeof c[key] === 'number' ? c[key] : null))
  const max = Math.max(1, ...vals.filter((v) => v != null)) * 1.15
  const base = vals[0]
  const bw = (W - PAD.l - PAD.r) / candidates.length
  const y = (v) => PAD.t + (1 - v / max) * (H - PAD.t - PAD.b)
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max)

  useScene(
    ref,
    ({ q }) => {
      gsap.fromTo(
        q('.dc-bar'),
        { attr: { y: H - PAD.b, height: 0 } },
        { attr: { y: (i, el) => +el.dataset.y, height: (i, el) => +el.dataset.h }, duration: 0.9, stagger: 0.07, ease: 'expo.out' }
      )
      gsap.fromTo(q('.dc-line'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2, ease: 'power2.inOut', delay: 0.2 })
    },
    [objective, candidates]
  )

  const pts = vals.map((v, i) => (v == null ? null : [PAD.l + bw * i + bw / 2, y(v)])).filter(Boolean)
  return (
    <svg ref={ref} className="dchart" viewBox={`0 0 ${W} ${H}`} role="group" aria-label={`Estimated exposure for ${candidates.length} departure windows`}>
      {ticks.map((t) => (
        <g key={t}>
          <line className="dc-grid" x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} />
          <text className="dc-axis" x={PAD.l - 10} y={y(t) + 4} textAnchor="end">
            {t.toFixed(0)}
          </text>
        </g>
      ))}
      <text className="dc-unit" x={PAD.l - 10} y={14} textAnchor="end">
        µg·h/m³
      </text>
      {candidates.map((c, i) => {
        const v = vals[i]
        const x = PAD.l + bw * i + bw * 0.18
        const w = bw * 0.64
        const tone = c.offset_hours === bestOffset && objective === 'cleanest' ? 'best' : v == null ? 'na' : base != null && v > base * 1.0001 ? 'high' : i === 0 ? 'now' : 'low'
        return (
          <g
            key={c.offset_hours}
            className={`dc-col${selected === i ? ' is-sel' : ''}`}
            onClick={() => onSelect(i)}
            role="button"
            tabIndex={0}
            aria-label={`Leave at ${fmtTime(c.departure.local)}: ${v == null ? 'unavailable' : `${v.toFixed(1)} micrograms hour per cubic metre`}`}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), onSelect(i))}
          >
            <rect className="dc-hit" x={PAD.l + bw * i} y={PAD.t} width={bw} height={H - PAD.t - PAD.b} />
            {v == null ? (
              <text className="dc-na" x={x + w / 2} y={H - PAD.b - 10} textAnchor="middle">
                n/a
              </text>
            ) : (
              <>
                <rect className={`dc-bar dc-bar--${tone}`} x={x} y={y(v)} width={w} height={H - PAD.b - y(v)} data-y={y(v)} data-h={H - PAD.b - y(v)} rx="8" />
                <text className="dc-val" x={x + w / 2} y={y(v) - 8} textAnchor="middle">
                  {v.toFixed(1)}
                </text>
              </>
            )}
            <text className="dc-x" x={x + w / 2} y={H - PAD.b + 22} textAnchor="middle">
              {fmtTime(c.departure.local)}
            </text>
            <text className="dc-x2" x={x + w / 2} y={H - PAD.b + 40} textAnchor="middle">
              {c.offset_hours === 0 ? 'as planned' : `+${c.offset_hours} h`}
            </text>
          </g>
        )
      })}
      {pts.length > 1 && <polyline className="dc-line" points={pts.map((p) => p.join(',')).join(' ')} />}
    </svg>
  )
}

export default function DeparturePage() {
  const { run, ensureResult, compare, journey } = useHawa()
  const navigate = useNavigate()
  const [objective, setObjective] = useState('cleanest')
  const [selected, setSelected] = useState(0)
  const res = run.result
  const dw = res?.departure_windows
  const candidates = useMemo(() => dw?.candidates || [], [dw])
  const rec = dw?.recommendation

  useEffect(() => {
    ensureResult()
  }, [ensureResult])
  useEffect(() => {
    if (!dw) return
    const i = candidates.findIndex((c) => c.offset_hours === rec?.best_offset_hours)
    setSelected(i >= 0 ? i : 0)
    if (!res.cleanest_route && candidates.every((c) => c.cleanest_exposure_ug_h_m3 == null)) setObjective('fastest')
  }, [dw, candidates, rec, res])

  if (run.status === 'loading') return <div className="page"><PageHead eyebrow="Departure planner" title="Scoring departure" em="windows…" /><Loading>Scoring the next six departure windows…</Loading></div>
  if (run.status === 'error')
    return (
      <div className="page">
        <PageHead eyebrow="Departure planner" title="When should" em="you leave?" />
        <ErrorPanel error={run.error} onRetry={() => compare(run.journey)} />
      </div>
    )
  if (!res)
    return (
      <div className="page">
        <PageHead eyebrow="Departure planner" title="When should" em="you leave?" />
        <Empty title="Compare a journey first">Departure windows are scored together with your route comparison.</Empty>
      </div>
    )
  if (!dw || !candidates.length)
    return (
      <div className="page">
        <PageHead eyebrow="Departure planner" title="When should" em="you leave?" />
        <Empty title="No departure windows were returned" to="/app/routes" cta="Back to routes">
          The server did not evaluate departure windows for this journey.
        </Empty>
      </div>
    )

  const cand = candidates[selected] || candidates[0]
  const recalc = async () => {
    const local = cand.departure.local // e.g. 2026-12-20T17:00+05:30
    const ok = await compare({ ...(run.journey || journey), date: local.slice(0, 10), time: local.slice(11, 16) })
    if (ok) navigate('/app/routes')
  }

  return (
    <div className="page">
      <PageHead eyebrow="Departure planner" title="Sometimes the best route is about" em="when you leave.">
        {res.request?.origin?.name || 'Origin'} → {res.request?.destination?.name || 'Destination'} · {candidates.length} hourly windows from {fmtWhen(candidates[0].departure.local)} IST
      </PageHead>

      <div className="grid grid--dep">
        <Card
          className="card--chart"
          title="Estimated exposure by departure time"
          chip={
            <div className="seg" role="radiogroup" aria-label="Route shown">
              <button type="button" role="radio" aria-checked={objective === 'cleanest'} className={objective === 'cleanest' ? 'is-on' : ''} onClick={() => setObjective('cleanest')}>
                Lowest-exposure route
              </button>
              <button type="button" role="radio" aria-checked={objective === 'fastest'} className={objective === 'fastest' ? 'is-on' : ''} onClick={() => setObjective('fastest')}>
                Fastest route
              </button>
            </div>
          }
        >
          <WindowsChart candidates={candidates} objective={objective} bestOffset={rec?.best_offset_hours} selected={selected} onSelect={setSelected} />
          <ul className="dlegend">
            <li>
              <i className="dl-best" /> Recommended window
            </li>
            <li>
              <i className="dl-low" /> Lower than the planned time
            </li>
            <li>
              <i className="dl-high" /> Higher than the planned time
            </li>
          </ul>
          <p className="muted small">{dw.caveat || dw.method}</p>
        </Card>

        <Stagger className="dep-side">
          <Card title="Recommendation" chip={rec?.meaningful ? <Chip tone="olive">Meaningful</Chip> : <Chip tone="sage">Within uncertainty</Chip>} className="card--rec">
            {rec?.best_departure ? (
              <>
                <p className="big-time">{fmtWhen(rec.best_departure.local, { date: false })}</p>
                <p>{rec.message}</p>
                <div className="stats stats--2">
                  <Stat label="Best window" value={fmtExposure(rec.best_cleanest_exposure_ug_h_m3)} />
                  <Stat label="As planned" value={fmtExposure(rec.leave_now_exposure_ug_h_m3)} sub={rec.improvement_vs_now_percent != null ? `${fmtPctRaw(rec.improvement_vs_now_percent)} difference` : null} />
                </div>
              </>
            ) : (
              <p>{rec?.message || 'No recommendation: exposure could not be estimated for these windows.'}</p>
            )}
          </Card>

          <Card title={`Leaving at ${fmtTime(cand.departure.local)}`} chip={<Chip tone={cand.status === 'ok' ? 'olive' : cand.status === 'partial' ? 'gold' : 'terracotta'}>{cand.status}</Chip>}>
            <div className="stats stats--2">
              <Stat label="Lowest-exposure route" value={fmtExposure(cand.cleanest_exposure_ug_h_m3)} sub={fmtMin(cand.cleanest_duration_min)} />
              <Stat label="Fastest route" value={fmtExposure(cand.fastest_exposure_ug_h_m3)} sub={fmtMin(cand.fastest_duration_min)} />
              <Stat label="Arrive" value={fmtTime(cand.arrival?.local)} />
              <Stat label="Data coverage" value={fmtPct(cand.coverage_time_fraction)} />
            </div>
            <button type="button" className="abtn abtn--solid" onClick={recalc} disabled={run.status === 'loading'}>
              {run.status === 'loading' ? <Spinner /> : null} Recalculate the journey for {fmtTime(cand.departure.local)}
            </button>
          </Card>
          <div className="provline">
            <Provenance mode={res.data_mode} /> <span className="muted small">Wording follows the backend: “lowest modelled exposure among evaluated windows”, never “clean air”.</span>
          </div>
        </Stagger>
      </div>
    </div>
  )
}
