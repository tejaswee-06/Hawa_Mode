import { useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { setUI } from '../lib/store'
import { rippleWipe } from '../lib/transitions'
import KineticText from '../components/landing/KineticText'
import SceneBg from '../components/landing/SceneBg'

/*
 * SCENE 06 — Departure planner. Pinned; scroll moves a scanner across six departure windows.
 * The trend line draws behind it, the readout follows it, and when it reaches the end the
 * lowest-scoring window is highlighted. Values are the blueprint's illustrative example.
 */
const WINDOWS = [
  { t: '10:00 AM', short: '10 AM', v: 68, level: 'Higher' },
  { t: '11:00 AM', short: '11 AM', v: 62, level: 'Higher' },
  { t: '12:00 PM', short: '12 PM', v: 55, level: 'Moderate' },
  { t: '1:00 PM', short: '1 PM', v: 48, level: 'Lower' },
  { t: '2:00 PM', short: '2 PM', v: 42, level: 'Lowest' },
  { t: '3:00 PM', short: '3 PM', v: 50, level: 'Lower' },
]
const BEST = 4
const W = 900
const H = 420
const L = 64
const R = 36
const T = 30
const B = 56
const x = (i) => L + (i * (W - L - R)) / (WINDOWS.length - 1)
const y = (v) => T + (1 - v / 100) * (H - T - B)
const PTS = WINDOWS.map((w, i) => [x(i), y(w.v)])

// Catmull-Rom → cubic Bézier for a soft but honest curve through every point
const curve = (() => {
  let d = `M${PTS[0][0]} ${PTS[0][1]}`
  for (let i = 0; i < PTS.length - 1; i++) {
    const p0 = PTS[i - 1] || PTS[i]
    const p1 = PTS[i]
    const p2 = PTS[i + 1]
    const p3 = PTS[i + 2] || p2
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
    d += ` C${c1[0].toFixed(1)} ${c1[1].toFixed(1)} ${c2[0].toFixed(1)} ${c2[1].toFixed(1)} ${p2[0]} ${p2[1]}`
  }
  return d
})()
const AREA = `${curve} L${PTS.at(-1)[0]} ${H - B} L${PTS[0][0]} ${H - B} Z`

export default function DeparturePlannerSection() {
  const root = useRef(null)
  const readT = useRef(null)
  const readV = useRef(null)
  const readL = useRef(null)

  useScene(root, ({ q, mobile }) => {
    rippleWipe(root.current)
    let shown = -1
    const show = (i) => {
      if (i === shown) return
      shown = i
      const w = WINDOWS[i]
      readT.current.textContent = w.t
      readV.current.textContent = w.v
      readL.current.textContent = w.level
      root.current.dataset.win = i
    }

    const scan = { p: 0 }
    const tl = gsap.timeline({
      defaults: { ease: 'none' },
      scrollTrigger: {
        id: 'departure',
        trigger: root.current,
        start: 'top top',
        end: mobile ? '+=220%' : '+=240%',
        scrub: 0.8,
        pin: true,
        anticipatePin: 1,
        onUpdate: (s) => s.isActive && setUI({ scene: 6, theme: 'dark' }),
      },
    })

    gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 55%', toggleActions: 'play none none reverse' } })
      .fromTo(q('.dp-head .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
      .fromTo(q('.dp-fade'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.07, duration: 0.8 }, 0.2)
      .fromTo(q('.dp-grid line'), { scaleX: 0, transformOrigin: '0% 50%' }, { scaleX: 1, duration: 1, stagger: 0.06, ease: 'power2.out' }, 0.2)
      .fromTo(q('.dp-axis'), { opacity: 0 }, { opacity: 1, duration: 0.6, stagger: 0.04 }, 0.4)

    tl.to({}, { duration: 0.2 })
      .fromTo(q('.dp-line'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 2 }, 0.2)
      .fromTo(q('.dp-area-clip'), { attr: { width: 0 } }, { attr: { width: W - L - R }, duration: 2 }, 0.2)
      .fromTo(q('.dp-scan'), { x: x(0) }, { x: x(WINDOWS.length - 1), duration: 2 }, 0.2)
      .to(scan, { p: 1, duration: 2, onUpdate: () => show(Math.round(scan.p * (WINDOWS.length - 1))) }, 0.2)
      .fromTo(q('.dp-dot'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.2, stagger: 0.36, ease: 'back.out(3)' }, 0.25)
      .fromTo(q('.dp-row-fill'), { scaleX: 0 }, { scaleX: (i, el) => +el.dataset.k, transformOrigin: '0% 50%', duration: 0.4, stagger: 0.36 }, 0.25)
      .fromTo(q('.dp-row'), { opacity: 0.35 }, { opacity: 1, duration: 0.2, stagger: 0.36 }, 0.25)
      // the answer
      .to(q('.dp-scan'), { opacity: 0, duration: 0.3 }, 2.3)
      .add(() => show(BEST), 2.3)
      .fromTo(q('.dp-best-ring'), { attr: { r: 8 }, opacity: 0 }, { attr: { r: 26 }, opacity: 1, duration: 0.4, ease: 'back.out(2)' }, 2.35)
      .fromTo(q('.dp-best-flag'), { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.3 }, 2.45)
      .fromTo(q('.dp-rec'), { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.5, ease: 'back.out(1.4)' }, 2.4)
      .to({}, { duration: 0.6 })
    show(0)
  })

  return (
    <section ref={root} id="departure" className="scene departure" data-theme="dark" data-scene="6" data-win="4">
      <SceneBg className="departure__bg">
        <div className="departure__rings" />
      </SceneBg>
      <div className="departure__inner">
        <div className="departure__copy">
          <p className="eyebrow dp-fade">
            <span className="eyebrow__num">06</span> Departure planner
          </p>
          <KineticText className="dp-head" parts={[{ t: 'Sometimes, the best route' }, { t: 'is about when you leave.', em: true }]} />
          <p className="copy__body dp-fade">
            For the same journey, Hawa Mode compares the next six departure windows and points out the one with the lowest estimated
            exposure.
          </p>

          <div className="dp-read dp-fade" aria-hidden="true">
            <span className="dp-read__k">Leaving at</span>
            <span ref={readT} className="dp-read__t">
              2:00 PM
            </span>
            <span className="dp-read__v">
              <b ref={readV}>42</b> pts · <span ref={readL}>Lowest</span>
            </span>
          </div>

          <div className="dp-rec">
            <span className="dp-rec__k">Suggested departure</span>
            <strong>2:00 PM</strong>
            <p>Lowest estimated exposure score among the six windows shown — 42 against 68 if you leave at 10:00 AM.</p>
          </div>
        </div>

        <div className="departure__chart">
          <div className="dp-chart-head dp-fade">
            <span>Estimated exposure trend · Dadar → Bandra</span>
            <span className="chip chip--gold">Illustrative forecast</span>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Illustrative exposure scores for six departure windows from 10 AM to 3 PM. Lowest at 2 PM with 42 points.">
            <defs>
              <linearGradient id="dp-area-g" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor="var(--gold)" stopOpacity=".42" />
                <stop offset="1" stopColor="var(--gold)" stopOpacity="0" />
              </linearGradient>
              <clipPath id="dp-clip">
                <rect className="dp-area-clip" x={L} y="0" width={W - L - R} height={H} />
              </clipPath>
            </defs>
            <g className="dp-grid">
              {[0, 25, 50, 75, 100].map((v) => (
                <g key={v}>
                  <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} />
                  <text className="dp-axis" x={L - 12} y={y(v) + 4} textAnchor="end">
                    {v}
                  </text>
                </g>
              ))}
            </g>
            {WINDOWS.map((w, i) => (
              <text key={w.t} className="dp-axis dp-axis--x" x={x(i)} y={H - B + 30} textAnchor="middle">
                {w.short}
              </text>
            ))}
            <path d={AREA} fill="url(#dp-area-g)" clipPath="url(#dp-clip)" />
            <path className="dp-line" d={curve} fill="none" stroke="var(--gold)" strokeWidth="4" strokeLinecap="round" />
            <g className="dp-scan">
              <line y1={T - 10} y2={H - B} stroke="var(--cream)" strokeWidth="1.4" strokeDasharray="3 5" />
            </g>
            {PTS.map(([px, py], i) => (
              <g key={i}>
                <circle className={`dp-dot${i === BEST ? ' is-best' : ''}`} cx={px} cy={py} r="7" />
              </g>
            ))}
            <circle className="dp-best-ring" cx={PTS[BEST][0]} cy={PTS[BEST][1]} r="8" />
            <g transform={`translate(${PTS[BEST][0]} ${PTS[BEST][1] + 50})`}>
              <g className="dp-best-flag">
                <rect x="-52" y="-15" width="104" height="30" rx="15" fill="var(--gold)" />
                <text y="5" textAnchor="middle">
                  Lowest · 42
                </text>
              </g>
            </g>
          </svg>

          <ul className="dp-rows">
            {WINDOWS.map((w, i) => (
              <li key={w.t} className={`dp-row${i === BEST ? ' is-best' : ''}`}>
                <span className="dp-row__t">{w.t}</span>
                <span className="dp-row__track">
                  <span className="dp-row-fill" data-k={(w.v / 100).toFixed(2)} />
                </span>
                <span className="dp-row__v">{w.v}</span>
                <span className="dp-row__l">{w.level}</span>
              </li>
            ))}
          </ul>
          <p className="dp-note dp-fade">
            Lower scores mean lower estimated exposure in this illustrative example. Real suggestions depend on available forecasts and
            data confidence. Forecast horizon: six hours.
          </p>
        </div>
      </div>
    </section>
  )
}
