import { useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { setUI } from '../lib/store'
import { rippleWipe } from '../lib/transitions'
import KineticText from '../components/landing/KineticText'
import SceneBg from '../components/landing/SceneBg'

/*
 * SCENE 02 — The urban air quality problem.
 * A dark street map. Three beats, scrubbed while pinned:
 *   1. Where  — haze gathers unevenly: busy junctions vs quieter streets.
 *   2. Which way — two routes between the same A and B fill different exposure meters.
 *   3. When — a clock turns and the haze breathes with the time of day.
 * Every quantity here is an illustration. The only figures quoted are two definitions
 * (what PM2.5 means and the WHO 24-hour guideline), both cited on screen.
 */
const BLOCKS = (() => {
  const out = []
  for (let r = 0; r < 6; r++)
    for (let c = 0; c < 8; c++) {
      if ((r === 3 && c > 0) || (c === 4 && r < 3)) continue
      out.push([60 + c * 112, 70 + r * 118, 92, 96])
    }
  return out
})()

const ROADS = [
  'M20 412 H980', // arterial
  'M500 40 V780',
  'M160 40 V780',
  'M720 40 V780',
  'M20 176 H980',
  'M20 648 H980',
  'M40 760 L420 410',
]
const ROUTE_BUSY = 'M110 600 V412 H720 V230 H880'
const ROUTE_QUIET = 'M110 600 V648 H500 V176 H880 V230'

// haze: [x, y, r, intensity 0-1, label]
const HAZE = [
  [330, 412, 120, 1, 'Busy junction'],
  [600, 412, 104, 0.9, null],
  [720, 300, 86, 0.75, 'Arterial road'],
  [300, 648, 64, 0.35, 'Quieter streets'],
  [500, 300, 56, 0.3, null],
  [860, 140, 48, 0.25, 'Open, breezy stretch'],
]

const BEATS = [
  {
    k: 'where',
    title: 'Where you travel',
    body: 'Air quality varies across a city. Busy junctions, arterial roads and open stretches can carry very different levels of fine particles.',
    fact: ['PM2.5', 'airborne particles 2.5 micrometres across or smaller — small enough to be breathed deep into the lungs.'],
  },
  {
    k: 'which',
    title: 'Which way you go',
    body: 'Exposure adds up minute by minute. A slightly longer route through cleaner streets can still mean breathing less polluted air overall.',
  },
  {
    k: 'when',
    title: 'When you leave',
    body: 'Traffic and weather change through the day, and so does the air. Leaving at another time can change what you breathe on the way.',
    fact: ['WHO guideline', 'a 24-hour average PM2.5 level of 15 µg/m³ (WHO Air Quality Guidelines, 2021).'],
  },
]

export default function UrbanRealitySection() {
  const root = useRef(null)

  useScene(root, ({ q, mobile }) => {
    rippleWipe(root.current)
    const loops = []

    // traffic: many vehicles on the arterial road, few on the quiet streets
    const cars = q('.ur-car')
    const busyCars = cars.filter((el) => el.classList.contains('is-busy'))
    cars.forEach((el) => {
      const busy = el.classList.contains('is-busy')
      const group = busy ? busyCars : cars.filter((c) => !c.classList.contains('is-busy'))
      const path = q(busy ? '.ur-lane-busy' : '.ur-lane-quiet')[0]
      const t = gsap.to(el, {
        motionPath: { path, align: path, alignOrigin: [0.5, 0.5] },
        duration: busy ? 9 : 7,
        ease: 'none',
        repeat: -1,
        paused: true,
      })
      t.progress(group.indexOf(el) / group.length)
      loops.push(t)
    })
    // haze breathes gently
    q('.ur-haze-core').forEach((el, i) => {
      loops.push(gsap.to(el, { scale: 1.08, transformOrigin: '50% 50%', duration: 2.4 + i * 0.3, yoyo: true, repeat: -1, ease: 'sine.inOut', paused: true }))
    })
    // drifting particles inside the haze
    q('.ur-mote').forEach((el, i) => {
      const t = gsap.to(el, { y: -18 - (i % 4) * 6, x: (i % 2 ? 1 : -1) * 8, opacity: 0, duration: 3 + (i % 5) * 0.4, repeat: -1, ease: 'sine.out', paused: true })
      t.progress((i * 0.37) % 1)
      loops.push(t)
    })

    const tl = gsap.timeline({
      defaults: { ease: 'none' },
      scrollTrigger: {
        id: 'reality',
        trigger: root.current,
        start: 'top top',
        end: mobile ? '+=300%' : '+=340%',
        scrub: 0.8,
        pin: true,
        anticipatePin: 1,
        onUpdate: (s) => s.isActive && setUI({ scene: 2, theme: 'dark' }),
        onToggle: (s) => loops.forEach((l) => (s.isActive ? l.play() : l.pause())),
      },
    })

    // arrival (plays as the ripple lands)
    gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 55%', toggleActions: 'play none none reverse' } })
      .fromTo(q('.ur-c0 .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
      .fromTo(q('.ur-c0 .ur-fade'), { opacity: 0, y: 16 }, { opacity: 1, y: 0, stagger: 0.08, duration: 0.8 }, 0.25)
      .fromTo(q('.ur-block'), { opacity: 0, scale: 0.85, transformOrigin: '50% 50%' }, { opacity: 1, scale: 1, duration: 0.8, stagger: { amount: 0.6, from: 'random' } }, 0.1)
      .fromTo(q('.ur-road'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2, stagger: 0.06, ease: 'power2.inOut' }, 0.2)
      .fromTo(q('.ur-end'), { scale: 0, transformOrigin: '50% 100%' }, { scale: 1, duration: 0.7, stagger: 0.12, ease: 'back.out(2)' }, 0.9)

    tl.to({}, { duration: 0.6 })
      // ---- beat 1: where --------------------------------------------------------
      .to(q('.ur-c0'), { opacity: 0, y: -30, duration: 0.5 }, 0.6)
      .fromTo(q('.ur-c1'), { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.5 }, 0.85)
      .fromTo(q('.ur-haze'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.9, stagger: 0.08, ease: 'power2.out' }, 0.7)
      .fromTo(q('.ur-haze-label'), { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.4, stagger: 0.08 }, 1.2)
      // ---- beat 2: which way --------------------------------------------------------
      .to(q('.ur-c1'), { opacity: 0, y: -30, duration: 0.5 }, 2.2)
      .fromTo(q('.ur-c2'), { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.5 }, 2.45)
      .to(q('.ur-haze-label'), { opacity: 0, duration: 0.3 }, 2.2)
      .fromTo(q('.ur-route-busy'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1, ease: 'power1.inOut' }, 2.3)
      .fromTo(q('.ur-route-quiet'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2, ease: 'power1.inOut' }, 2.4)
      .fromTo(q('.ur-meters'), { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.4 }, 2.5)
      .fromTo(q('.ur-meter-fill.is-busy'), { scaleX: 0 }, { scaleX: 0.82, transformOrigin: '0% 50%', duration: 1 }, 2.6)
      .fromTo(q('.ur-meter-fill.is-quiet'), { scaleX: 0 }, { scaleX: 0.44, transformOrigin: '0% 50%', duration: 1 }, 2.7)
      // ---- beat 3: when ---------------------------------------------------------------
      .to(q('.ur-c2'), { opacity: 0, y: -30, duration: 0.5 }, 3.9)
      .fromTo(q('.ur-c3'), { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.5 }, 4.15)
      .to(q('.ur-meters'), { opacity: 0.25, duration: 0.4 }, 3.9)
      .fromTo(q('.ur-clock'), { scale: 0, rotation: -40, transformOrigin: '50% 50%' }, { scale: 1, rotation: 0, duration: 0.6, ease: 'back.out(1.6)' }, 4.0)
      .fromTo(q('.ur-hand'), { rotation: -60 }, { rotation: 120, svgOrigin: '0 0', duration: 1.6 }, 4.3)
      .to(q('.ur-haze'), { keyframes: { scale: [1, 1.25, 0.7, 0.85], easeEach: 'sine.inOut' }, duration: 1.6 }, 4.3)
      .fromTo(q('.ur-time'), { textContent: 0 }, { textContent: 6, duration: 1.6, snap: { textContent: 1 } }, 4.3)
      .to({}, { duration: 0.8 })

    if (tl.scrollTrigger.isActive) loops.forEach((l) => l.play())
  })

  const motes = []
  HAZE.forEach(([x, y, r, k], hi) => {
    const n = Math.round(4 + k * 10)
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + hi
      const d = r * (0.2 + ((i * 37) % 10) / 14)
      motes.push([x + Math.cos(a) * d, y + Math.sin(a) * d * 0.8, 1.6 + (i % 3) * 0.9])
    }
  })

  return (
    <section ref={root} id="reality" className="scene reality" data-theme="dark" data-scene="2">
      <SceneBg className="reality__bg">
        <div className="reality__grid" />
      </SceneBg>

      <div className="reality__visual" aria-hidden="true">
        <svg viewBox="0 0 1000 800" preserveAspectRatio="xMidYMid meet">
          <defs>
            <radialGradient id="ur-haze-g">
              <stop offset="0" stopColor="var(--terracotta)" stopOpacity=".75" />
              <stop offset=".55" stopColor="var(--gold)" stopOpacity=".28" />
              <stop offset="1" stopColor="var(--gold)" stopOpacity="0" />
            </radialGradient>
          </defs>

          {BLOCKS.map(([x, y, w, h], i) => (
            <rect key={i} className="ur-block" x={x} y={y} width={w} height={h} rx="14" />
          ))}
          {ROADS.map((d, i) => (
            <path key={d} className={`ur-road${i === 0 ? ' is-main' : ''}`} d={d} />
          ))}
          <path className="ur-lane-busy" d="M20 412 H980" fill="none" stroke="none" />
          <path className="ur-lane-quiet" d="M20 648 H980" fill="none" stroke="none" />

          {HAZE.map(([x, y, r, k, label], i) => (
            <g key={i} className="ur-haze">
              <circle className="ur-haze-core" cx={x} cy={y} r={r} fill="url(#ur-haze-g)" opacity={0.35 + k * 0.65} />
              {label && (
                <g className="ur-haze-label">
                  <line x1={x} y1={y - r * 0.35} x2={x} y2={y - r - 8} stroke="var(--cream)" strokeWidth="1.2" opacity=".6" />
                  <text x={x} y={y - r - 16} textAnchor="middle">
                    {label}
                  </text>
                </g>
              )}
            </g>
          ))}
          {motes.map(([x, y, r], i) => (
            <circle key={i} className="ur-mote" cx={x} cy={y} r={r} />
          ))}

          {Array.from({ length: 9 }).map((_, i) => (
            <rect key={`b${i}`} className="ur-car is-busy" width="22" height="11" rx="4" x="-11" y="-5.5" />
          ))}
          {Array.from({ length: 3 }).map((_, i) => (
            <rect key={`q${i}`} className="ur-car is-quiet" width="22" height="11" rx="4" x="-11" y="-5.5" />
          ))}

          <path className="ur-route ur-route-busy" d={ROUTE_BUSY} />
          <path className="ur-route ur-route-quiet" d={ROUTE_QUIET} />

          <g className="ur-end" transform="translate(110 600)">
            <circle r="20" fill="var(--cream)" />
            <text className="ur-end-t" y="7" textAnchor="middle">A</text>
          </g>
          <g className="ur-end" transform="translate(880 230)">
            <circle r="20" fill="var(--gold)" />
            <text className="ur-end-t" y="7" textAnchor="middle">B</text>
          </g>

          <g className="ur-clock" transform="translate(130 150)">
            <circle r="74" fill="var(--olive-deep)" stroke="var(--gold)" strokeWidth="2" />
            {Array.from({ length: 12 }).map((_, i) => (
              <line key={i} x1="0" y1="-62" x2="0" y2={i % 3 ? -56 : -50} stroke="var(--cream)" strokeWidth={i % 3 ? 1.5 : 3} transform={`rotate(${i * 30})`} opacity=".8" />
            ))}
            <line className="ur-hand" x1="0" y1="8" x2="0" y2="-48" stroke="var(--gold)" strokeWidth="4" strokeLinecap="round" />
            <circle r="6" fill="var(--terracotta)" />
            <text className="ur-clock-t" y="104" textAnchor="middle">
              +<tspan className="ur-time">0</tspan> hours
            </text>
          </g>

          <g transform="translate(560 690)">
          <g className="ur-meters">
            <text className="ur-meter-k" y="0">Exposure along the way · illustrative</text>
            <g transform="translate(0 22)">
              <rect width="400" height="14" rx="7" className="ur-meter-bg" />
              <rect width="400" height="14" rx="7" className="ur-meter-fill is-busy" />
              <text className="ur-meter-l" y="36">Via the arterial road</text>
            </g>
            <g transform="translate(0 78)">
              <rect width="400" height="14" rx="7" className="ur-meter-bg" />
              <rect width="400" height="14" rx="7" className="ur-meter-fill is-quiet" />
              <text className="ur-meter-l" y="36">Via quieter streets</text>
            </g>
          </g>
          </g>
        </svg>
      </div>

      <div className="reality__copy">
        <div className="copy ur-c0">
          <p className="eyebrow ur-fade">
            <span className="eyebrow__num">02</span> The urban air problem
          </p>
          <KineticText parts={[{ t: 'Every route has a' }, { t: 'different story.', em: true }]} />
          <p className="copy__body ur-fade">Two journeys between the same places can look alike on a map. The air along them may not be.</p>
        </div>
        {BEATS.map((b, i) => (
          <div key={b.k} className={`copy ur-c${i + 1}`}>
            <p className="eyebrow">
              <span className="eyebrow__num">0{i + 1}</span> of 03
            </p>
            <h3 className="reality__beat">{b.title}</h3>
            <p className="copy__body">{b.body}</p>
            {b.fact && (
              <p className="reality__fact">
                <strong>{b.fact[0]}</strong> — {b.fact[1]}
              </p>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}
