import { useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import KineticText from '../components/landing/KineticText'
import { LAND, PLACES } from '../graphics/mumbai'

/*
 * SCENE 07 — City insights.
 * What the insights view offers, shown with sample values (all labelled). The only real
 * facts here are the CPCB AQI category bands, the data source the backend uses and the
 * corridor the current build covers.
 */
const AQI_BANDS = [
  [0, 50, 'Good', '#899477'],
  [50, 100, 'Satisfactory', '#a9b07f'],
  [100, 200, 'Moderate', '#C5A66A'],
  [200, 300, 'Poor', '#B96F58'],
  [300, 400, 'Very poor', '#8d4f3d'],
  [400, 500, 'Severe', '#4a2f26'],
]
const SAMPLE_AQI = 142
const TREND = [48, 44, 39, 35, 31, 34, 29]
const HOURS = ['8', '9', '10', '11', '12', '1', '2']
const AREAS = [
  { k: 'dadar', v: 48 },
  { k: 'andheri', v: 41 },
  { k: 'bandra', v: 29 },
]

const GC = [150, 150]
const GR = 112
const ang = (v) => Math.PI + (v / 500) * Math.PI
const arc = (a0, a1, r = GR) => {
  const p = (a) => [GC[0] + Math.cos(a) * r, GC[1] + Math.sin(a) * r]
  const [x0, y0] = p(a0)
  const [x1, y1] = p(a1)
  return `M${x0.toFixed(1)} ${y0.toFixed(1)} A${r} ${r} 0 0 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`
}

const TW = 460
const TH = 200
const tx = (i) => 28 + (i * (TW - 56)) / (TREND.length - 1)
const ty = (v) => 20 + (1 - (v - 20) / 36) * (TH - 52)
const TREND_D = TREND.map((v, i) => `${i ? 'L' : 'M'}${tx(i).toFixed(1)} ${ty(v).toFixed(1)}`).join(' ')

const METHOD = [
  ['Source', 'Open-Meteo air-quality and weather data (PM2.5, wind, humidity, temperature).'],
  ['Exposure', 'Estimated PM2.5 concentration along a route, multiplied by time spent on it (µg·h/m³).'],
  ['Freshness', 'Every reading will carry its timestamp, so you can see how recent it is.'],
  ['Honesty', 'Values on this page are samples. Live figures appear only in the planner.'],
]

const Chip = ({ children, tone = 'olive' }) => <span className={`chip chip--${tone}`}>{children}</span>

export default function CityInsightsSection() {
  const root = useRef(null)

  useScene(root, ({ q }) => {
    gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 60%', toggleActions: 'play none none reverse' } })
      .fromTo(q('.ci-head .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
      .fromTo(q('.ci-fade'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.07, duration: 0.8 }, 0.2)
      .fromTo(q('.ci-tile'), { opacity: 0, y: 60 }, { opacity: 1, y: 0, duration: 1.1, stagger: 0.1, ease: 'expo.out' }, 0.2)
      // gauge
      .fromTo(q('.ci-band'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.5, stagger: 0.12, ease: 'power1.inOut' }, 0.6)
      .fromTo(q('.ci-needle'), { rotation: 0 }, { rotation: (SAMPLE_AQI / 500) * 180, svgOrigin: `${GC[0]} ${GC[1]}`, duration: 1.6, ease: 'elastic.out(1, 0.55)' }, 1.0)
      .fromTo(q('.ci-aqi'), { textContent: 0 }, { textContent: SAMPLE_AQI, snap: { textContent: 1 }, duration: 1.4, ease: 'power2.out' }, 1.0)
      // trend
      .fromTo(q('.ci-trend-line'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.6, ease: 'power2.inOut' }, 0.8)
      .fromTo(q('.ci-trend-area'), { opacity: 0 }, { opacity: 1, duration: 1 }, 1.4)
      .fromTo(q('.ci-trend-dot'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.3, stagger: 0.18, ease: 'back.out(3)' }, 0.9)
      // map
      .fromTo(q('.ci-coast'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.6, ease: 'power2.inOut' }, 0.7)
      .fromTo(q('.ci-bubble'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.9, stagger: 0.15, ease: 'back.out(1.8)' }, 1.3)
      .fromTo(q('.ci-area-fill'), { scaleX: 0 }, { scaleX: (i, el) => +el.dataset.k, transformOrigin: '0% 50%', duration: 1, stagger: 0.12 }, 1.3)
      // coverage
      .fromTo(q('.ci-corridor'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2, ease: 'power2.inOut' }, 1.0)
      .fromTo(q('.ci-cov-pin'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.6, stagger: 0.2, ease: 'back.out(2)' }, 1.5)
      // method rows
      .fromTo(q('.ci-method li'), { opacity: 0, x: 20 }, { opacity: 1, x: 0, duration: 0.6, stagger: 0.1 }, 1.0)

    gsap.to(q('.ci-bubble-pulse'), { attr: { r: (i, el) => +el.dataset.r * 1.7 }, opacity: 0, duration: 2.4, ease: 'power2.out', repeat: -1, stagger: 0.6 })
    gsap.fromTo(q('.ci-tile--map svg'), { y: 30 }, { y: -20, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top bottom', end: 'bottom top', scrub: 0.6 } })
  })

  const mapT = 'translate(-20 -26) scale(.48)'

  return (
    <section ref={root} id="insights" className="scene insights" data-theme="light" data-scene="7">
      <div className="insights__bg" aria-hidden="true" />
      <div className="insights__grid">
        <div className="ci-intro">
          <p className="eyebrow ci-fade">
            <span className="eyebrow__num">07</span> City insights
          </p>
          <KineticText className="ci-head" parts={[{ t: 'Understand' }, { t: 'the air around you.', em: true }]} />
          <p className="copy__body ci-fade">
            Beyond single trips, Hawa Mode turns air-quality data into views you can read at a glance: the overall picture, how PM2.5
            moves through the day and how areas compare.
          </p>
          <p className="illustrative ci-fade">All figures in this section are sample values, not live readings.</p>
        </div>

        <article className="ci-tile ci-tile--gauge">
          <header>
            <h3>Air quality overview</h3>
            <Chip tone="terracotta">Sample</Chip>
          </header>
          <svg viewBox="0 0 300 190" role="img" aria-label={`Sample AQI gauge reading ${SAMPLE_AQI}, in the Moderate band.`}>
            {AQI_BANDS.map(([a, b, , c]) => (
              <path key={a} className="ci-band" d={arc(ang(a) + 0.02, ang(b) - 0.02)} stroke={c} />
            ))}
            <g className="ci-needle">
              <line x1={GC[0]} y1={GC[1]} x2={GC[0] - GR + 22} y2={GC[1]} stroke="var(--espresso)" strokeWidth="4" strokeLinecap="round" />
            </g>
            <circle cx={GC[0]} cy={GC[1]} r="9" fill="var(--espresso)" />
            <text className="ci-gauge-n" x={GC[0]} y={GC[1] + 38} textAnchor="middle">
              AQI <tspan className="ci-aqi">{SAMPLE_AQI}</tspan>
            </text>
          </svg>
          <p className="ci-gauge-l">
            <b>Moderate</b> band
          </p>
          <ul className="ci-legend">
            {AQI_BANDS.map(([a, b, l, c]) => (
              <li key={l}>
                <i style={{ background: c }} />
                {l} <span>{a === 0 ? 0 : a + 1}–{b}</span>
              </li>
            ))}
          </ul>
          <p className="ci-src">Bands: India&apos;s National AQI (CPCB)</p>
        </article>

        <article className="ci-tile ci-tile--cov">
          <header>
            <h3>Data coverage</h3>
            <Chip>Current build</Chip>
          </header>
          <svg viewBox="0 0 220 180" aria-hidden="true">
            <path className="ci-corridor-bg" d="M40 150 C80 120 70 80 110 64 S170 40 182 26" />
            <path className="ci-corridor" d="M40 150 C80 120 70 80 110 64 S170 40 182 26" />
            <g className="ci-cov-pin" transform="translate(40 150)">
              <circle r="11" fill="var(--olive-deep)" />
              <circle r="4" fill="var(--cream)" />
            </g>
            <g className="ci-cov-pin" transform="translate(182 26)">
              <circle r="11" fill="var(--gold)" stroke="var(--olive-deep)" strokeWidth="2" />
            </g>
            <text className="ci-cov-t" x="58" y="166">
              Bandra West
            </text>
            <text className="ci-cov-t" x="172" y="58" textAnchor="end">
              Goregaon West
            </text>
          </svg>
          <p>
            Routing currently covers the <b>Bandra West ↔ Goregaon West</b> corridor. More of Mumbai comes next.
          </p>
        </article>

        <article className="ci-tile ci-tile--trend">
          <header>
            <h3>PM2.5 through the day</h3>
            <Chip tone="terracotta">Sample</Chip>
          </header>
          <svg viewBox={`0 0 ${TW} ${TH}`} role="img" aria-label="Sample hourly PM2.5 trend from 8 AM to 2 PM, falling from 48 to 29 micrograms per cubic metre.">
            <defs>
              <linearGradient id="ci-trend-g" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor="var(--olive)" stopOpacity=".3" />
                <stop offset="1" stopColor="var(--olive)" stopOpacity="0" />
              </linearGradient>
            </defs>
            {[24, 32, 40, 48, 56].map((v) => (
              <g key={v}>
                <line className="ci-trend-grid" x1="28" x2={TW - 28} y1={ty(v)} y2={ty(v)} />
              </g>
            ))}
            <path className="ci-trend-area" d={`${TREND_D} L${tx(TREND.length - 1)} ${TH - 32} L${tx(0)} ${TH - 32} Z`} fill="url(#ci-trend-g)" />
            <path className="ci-trend-line" d={TREND_D} />
            {TREND.map((v, i) => (
              <g key={i}>
                <circle className="ci-trend-dot" cx={tx(i)} cy={ty(v)} r="5.5" />
                <text className="ci-trend-x" x={tx(i)} y={TH - 8} textAnchor="middle">
                  {HOURS[i]}
                  {i === 0 ? ' AM' : i === TREND.length - 1 ? ' PM' : ''}
                </text>
              </g>
            ))}
            <text className="ci-trend-v" x={tx(0) + 10} y={ty(TREND[0]) - 12}>
              48 µg/m³
            </text>
            <text className="ci-trend-v" x={tx(TREND.length - 1) - 6} y={ty(TREND.at(-1)) - 14} textAnchor="end">
              29
            </text>
          </svg>
          <p className="ci-cap">Mornings can carry more fine particles than afternoons — patterns like this shape departure advice.</p>
        </article>

        <article className="ci-tile ci-tile--map">
          <header>
            <h3>Area-wise comparison</h3>
            <Chip tone="terracotta">Sample</Chip>
          </header>
          <div className="ci-map-wrap">
            <svg className="ci-map" viewBox="0 0 260 300" aria-hidden="true">
              <g transform={mapT}>
                <path d={LAND} fill="var(--beige)" />
                <path className="ci-coast" d={LAND} fill="none" stroke="var(--olive-deep)" strokeWidth="3" />
                {AREAS.map((a) => {
                  const p = PLACES[a.k]
                  const r = 10 + a.v * 0.9
                  return (
                    <g key={a.k}>
                      <circle className="ci-bubble-pulse" cx={p.x} cy={p.y} r={r} data-r={r} fill="none" stroke="var(--terracotta)" strokeWidth="3" />
                      <circle className="ci-bubble" cx={p.x} cy={p.y} r={r} fill="var(--terracotta)" fillOpacity={0.25 + a.v / 120} />
                    </g>
                  )
                })}
              </g>
            </svg>
            <ul className="ci-areas">
              {AREAS.map((a) => (
                <li key={a.k}>
                  <span>
                    {PLACES[a.k].label}
                    <b>{a.v} µg/m³</b>
                  </span>
                  <span className="ci-area-track">
                    <span className="ci-area-fill" data-k={(a.v / 60).toFixed(2)} />
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </article>

        <article className="ci-tile ci-tile--method">
          <header>
            <h3>Data &amp; methodology</h3>
          </header>
          <ul className="ci-method">
            {METHOD.map(([k, v]) => (
              <li key={k}>
                <b>{k}</b>
                <span>{v}</span>
              </li>
            ))}
          </ul>
        </article>
      </div>
    </section>
  )
}
