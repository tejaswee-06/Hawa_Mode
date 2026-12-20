import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, istNow, placeLabel, validateJourney } from '../lib/api'
import { useHawa } from '../lib/journey'
import { useToast } from '../lib/toast'
import { fmtAge, fmtPm, fmtWhen } from '../lib/format'
import { Card, Chip, ErrorPanel, Loading, PageHead, Provenance, Spinner, Stagger, Stat } from '../components/app/ui'

function PlaceField({ id, label, value, onChange, locations, error }) {
  const isCoords = value.kind === 'coords'
  return (
    <fieldset className={`field place${error ? ' has-error' : ''}`} data-tour={id}>
      <legend className="field__label">{label}</legend>
      <div className="place__row">
        <select
          id={`${id}-select`}
          aria-label={`${label} location`}
          value={isCoords ? '__coords' : value.name || ''}
          onChange={(e) =>
            onChange(e.target.value === '__coords' ? { kind: 'coords', lat: '', lon: '' } : { kind: 'named', name: e.target.value })
          }
        >
          {!locations.length && <option value="">Loading locations…</option>}
          {locations.map((l) => (
            <option key={l.name} value={l.name}>
              {l.name}
            </option>
          ))}
          <option value="__coords">Exact coordinates (lat, lon)…</option>
        </select>
      </div>
      {isCoords && (
        <div className="place__coords">
          <label>
            <span>Latitude</span>
            <input inputMode="decimal" placeholder="19.1000" value={value.lat} onChange={(e) => onChange({ ...value, lat: e.target.value })} />
          </label>
          <label>
            <span>Longitude</span>
            <input inputMode="decimal" placeholder="72.8350" value={value.lon} onChange={(e) => onChange({ ...value, lon: e.target.value })} />
          </label>
        </div>
      )}
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  )
}

function EnvSummary() {
  const [state, setState] = useState({ loading: true })
  const load = async () => {
    setState({ loading: true })
    try {
      const [status, series] = await Promise.all([api.forecastStatus(), api.forecastSeries(3, 6).catch(() => null)])
      setState({ status, series })
    } catch (error) {
      setState({ error })
    }
  }
  useEffect(() => {
    load()
  }, [])

  if (state.loading) return <Loading>Reading the latest environmental snapshot…</Loading>
  if (state.error) return <ErrorPanel error={state.error} onRetry={load} />
  const s = state.status
  const pts = state.series?.points || []
  const nowPt = [...pts].reverse().find((p) => p.is_past) || pts[0]
  const tone = s.status === 'ok' ? 'olive' : s.status === 'stale' ? 'gold' : 'terracotta'
  return (
    <div className="env">
      <div className="env__top">
        <Chip tone={tone}>{s.status === 'ok' ? 'Data available' : s.status === 'stale' ? 'Data is stale' : 'No data yet'}</Chip>
        <Provenance mode={s.data_mode} />
      </div>
      {nowPt ? (
        <div className="env__pm">
          <span className="env__pm-k">Corridor PM2.5 · model estimate for {fmtWhen(nowPt.valid_time_utc, { date: false })}</span>
          <span className="env__pm-v">{fmtPm(nowPt.mean_pm25_ug_m3)}</span>
          <span className="env__pm-s">
            Mean of {nowPt.anchors_valid} corridor anchor{nowPt.anchors_valid === 1 ? '' : 's'} (range {nowPt.min_pm25_ug_m3}–{nowPt.max_pm25_ug_m3}). Regional model, not a street sensor.
          </span>
        </div>
      ) : (
        <p className="env__none">No PM2.5 values are available for the current hour. Route times still work; the lowest-exposure route may be unavailable.</p>
      )}
      <div className="stats stats--2">
        <Stat label="Latest retrieval" value={s.latest_retrieved_at ? fmtWhen(s.latest_retrieved_at) : '—'} sub={s.data_age_hours != null ? fmtAge(s.data_age_hours) : 'never'} />
        <Stat
          label="Forecast horizon"
          value={s.forecast_horizon?.hours != null ? `${Math.round(s.forecast_horizon.hours)} h` : '—'}
          sub={s.forecast_horizon?.end_utc ? `until ${fmtWhen(s.forecast_horizon.end_utc)}` : null}
        />
        <Stat label="Model resolution" value={`~${s.resolution?.spatial_km_approx ?? 45} km`} sub={s.resolution?.temporal} />
        <Stat label="Fresh after" value={`${s.stale_after_hours} h`} sub={`${s.valid_records_used} valid · ${s.missing_records} missing · ${s.stale_records} stale`} />
      </div>
      {(s.data_mode_warning || s.flags?.includes('low-spatial-resolution')) && (
        <ul className="warnings">
          {s.data_mode_warning && <li>{s.data_mode_warning}</li>}
          {s.flags?.includes('low-spatial-resolution') && (
            <li>Low spatial resolution: one model cell can cover the whole corridor, so route differences come mostly from road types.</li>
          )}
        </ul>
      )}
      <Link className="text-link" to="/app/insights">
        Open city insights →
      </Link>
    </div>
  )
}

export default function PlannerPage() {
  const { journey, compare, run, meta, health, saved, saveJourney, removeSaved } = useHawa()
  const [form, setForm] = useState(journey)
  const [errors, setErrors] = useState({})
  const navigate = useNavigate()
  const { push } = useToast()
  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }))
  const loading = run.status === 'loading'

  useEffect(() => setForm(journey), [journey])

  const submit = async (e) => {
    e.preventDefault()
    const errs = validateJourney(form, { bbox: meta.bbox })
    setErrors(errs)
    if (Object.keys(errs).length) {
      push('Check the highlighted fields.', 'warn')
      return
    }
    const res = await compare(form, { force: true }) // a button press always recomputes
    if (res) navigate('/app/routes')
  }

  const swap = () => setForm((f) => ({ ...f, origin: f.destination, destination: f.origin }))
  const now = () => {
    const t = istNow()
    setForm((f) => ({ ...f, date: t.date, time: t.time }))
  }
  const save = () => {
    const errs = validateJourney(form, { bbox: meta.bbox })
    if (errs.origin || errs.destination) return setErrors(errs)
    saveJourney(form, `${placeLabel(form.origin)} → ${placeLabel(form.destination)}`)
    push('Journey saved in this browser.', 'ok')
  }

  return (
    <div className="page">
      <PageHead eyebrow="Commute planner" title="Plan your" em="journey.">
        Compare the fastest route with the route of lowest estimated PM2.5 exposure, then see when leaving would expose you to less polluted air.
      </PageHead>

      <Stagger className="grid grid--planner">
        <Card className="card--form" title="Where and when" chip={<Chip tone="sage">Pilot: Bandra West ↔ Goregaon West</Chip>}>
          {health.state === 'offline' && (
            <ErrorPanel
              error={{ kind: 'offline', message: 'Cannot reach the Hawa Mode server.', howToFix: 'Start it with START_HAWA_MODE.bat, then reload this page.' }}
            />
          )}
          <form className="planner" onSubmit={submit} noValidate>
            <div className="planner__places">
              <PlaceField id="origin" label="From" value={form.origin} onChange={set('origin')} locations={meta.locations} error={errors.origin} />
              <button type="button" className="swap" onClick={swap} aria-label="Swap origin and destination">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <path d="M7 4v16M3 8l4-4 4 4M17 20V4M13 16l4 4 4-4" />
                </svg>
              </button>
              <PlaceField id="destination" label="To" value={form.destination} onChange={set('destination')} locations={meta.locations} error={errors.destination} />
            </div>
            <div className="planner__when" data-tour="when">
              <label className={`field${errors.date ? ' has-error' : ''}`}>
                <span className="field__label">Departure date</span>
                <input type="date" value={form.date} onChange={(e) => set('date')(e.target.value)} required />
                {errors.date && <span className="field__error">{errors.date}</span>}
              </label>
              <label className={`field${errors.time ? ' has-error' : ''}`}>
                <span className="field__label">Departure time (IST)</span>
                <input type="time" value={form.time} onChange={(e) => set('time')(e.target.value)} required />
                {errors.time && <span className="field__error">{errors.time}</span>}
              </label>
              <button type="button" className="abtn abtn--quiet" onClick={now}>
                Leave now
              </button>
            </div>
            <p className="planner__hint">
              {meta.note || 'Named places are approximate locality points.'} Points more than 1 km from the corridor&apos;s road graph are rejected by the server.
            </p>
            {run.status === 'error' && <ErrorPanel error={run.error} title="Route comparison failed" />}
            <div className="planner__actions">
              <button type="submit" className="abtn abtn--solid abtn--lg" disabled={loading} data-tour="submit">
                {loading ? (
                  <>
                    <Spinner label="Comparing routes" /> Comparing routes…
                  </>
                ) : (
                  <>Find routes →</>
                )}
              </button>
              <button type="button" className="abtn abtn--ghost" onClick={save}>
                Save journey
              </button>
            </div>
          </form>
        </Card>

        <Card className="card--env" title="Mumbai environmental status" data-tour="env">
          <EnvSummary />
        </Card>
      </Stagger>

      <section id="saved" className="saved" aria-labelledby="saved-h">
        <h2 id="saved-h" className="section-title">
          Saved journeys <small>stored in this browser only</small>
        </h2>
        {saved.length === 0 ? (
          <p className="muted">No saved journeys yet. Fill in the form and press “Save journey”.</p>
        ) : (
          <ul className="saved__list">
            {saved.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  className="saved__use"
                  onClick={() => {
                    const t = istNow()
                    setForm({ origin: s.origin, destination: s.destination, date: t.date, time: s.time || t.time })
                    push('Journey loaded into the form.', 'ok')
                  }}
                >
                  <strong>{s.label}</strong>
                  <span>Usual time {s.time} IST</span>
                </button>
                <button type="button" className="saved__del" aria-label={`Delete ${s.label}`} onClick={() => removeSaved(s.id)}>
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
