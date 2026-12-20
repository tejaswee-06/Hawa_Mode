import { useRef, useState } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import KineticText from '../components/landing/KineticText'

/*
 * SCENE 03 — Introducing Hawa Mode.
 * A "journey lens": one route crosses the centre while four factors orbit it. Data dots
 * travel from each factor into the lens, which is how a journey gets evaluated.
 * Hovering a factor in the list (or its node) brings it forward.
 */
const C = 360
const FACTORS = [
  { k: 'time', x: C, y: 74, short: 'Travel time', title: 'Estimated travel time', body: 'How long each possible route is likely to take.', lx: 0, ly: -64, anchor: 'middle' },
  { k: 'pm', x: 646, y: C, short: 'PM2.5 exposure', title: 'Estimated PM2.5 exposure', body: 'Fine-particle pollution you are likely to pass through along the way.', lx: 0, ly: 76, anchor: 'middle' },
  { k: 'env', x: C, y: 646, short: 'Conditions', title: 'Environmental conditions', body: 'Air-quality and weather inputs such as wind, humidity and temperature.', lx: 0, ly: 80, anchor: 'middle' },
  { k: 'when', x: 74, y: C, short: 'Departure time', title: 'Departure-time comparison', body: 'How the same trip compares if you leave a little earlier or later.', lx: 0, ly: 76, anchor: 'middle' },
]

const Icon = ({ k }) => {
  const s = { fill: 'none', stroke: 'var(--olive-deep)', strokeWidth: 2.6, strokeLinecap: 'round', strokeLinejoin: 'round' }
  if (k === 'time')
    return (
      <g {...s}>
        <circle r="15" />
        <path d="M0 -8 V0 L6 5" />
      </g>
    )
  if (k === 'pm')
    return (
      <g fill="var(--olive-deep)">
        {[[-9, -6, 3.4], [4, -10, 2.4], [10, 2, 3.6], [-3, 4, 2.6], [-10, 9, 2], [5, 11, 2.8]].map(([x, y, r], i) => (
          <circle key={i} cx={x} cy={y} r={r} />
        ))}
      </g>
    )
  if (k === 'env')
    return (
      <g {...s}>
        <path d="M-16 -6 H6 a5 5 0 1 0 -5 -5" />
        <path d="M-16 2 H12 a5 5 0 1 1 -5 5" />
        <path d="M-16 10 H0" />
      </g>
    )
  return (
    <g {...s}>
      <rect x="-15" y="-13" width="30" height="27" rx="5" />
      <path d="M-15 -4 H15 M-7 -17 V-10 M7 -17 V-10" />
      <circle cx="3" cy="6" r="2.4" fill="var(--terracotta)" stroke="none" />
    </g>
  )
}

const ROUTE = 'M70 520 C190 520 220 420 300 400 S430 330 470 300 S580 210 650 210'

export default function IntroductionSection() {
  const root = useRef(null)
  const [focus, setFocus] = useState(null)

  useScene(root, ({ q }) => {
    const loops = []
    q('.in-packet').forEach((el, i) => {
      const path = q('.in-link')[i % FACTORS.length]
      const t = gsap.to(el, { motionPath: { path, align: path, alignOrigin: [0.5, 0.5] }, duration: 2.2, ease: 'power1.in', repeat: -1, repeatDelay: 0.4, paused: true })
      t.progress((Math.floor(i / FACTORS.length) * 0.5 + (i % FACTORS.length) * 0.13) % 1)
      loops.push(t)
    })
    loops.push(gsap.to(q('.in-traveller'), { motionPath: { path: q('.in-route')[0], align: q('.in-route')[0], alignOrigin: [0.5, 0.5] }, duration: 6, ease: 'sine.inOut', repeat: -1, yoyo: true, paused: true }))

    gsap.timeline({
      scrollTrigger: {
        trigger: root.current,
        start: 'top 62%',
        toggleActions: 'play none none reverse',
      },
    })
      .fromTo(q('.in-head .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
      .fromTo(q('.in-fade'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.07, duration: 0.8 }, 0.2)
      .fromTo(q('.in-ring'), { drawSVG: '50% 50%' }, { drawSVG: '0% 100%', duration: 1.6, stagger: 0.12, ease: 'power2.inOut' }, 0.1)
      .fromTo(q('.in-core'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 1, ease: 'expo.out' }, 0.3)
      .fromTo(q('.in-route'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.4, ease: 'power2.inOut' }, 0.5)
      .fromTo(q('.in-end'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.6, stagger: 0.2, ease: 'back.out(2)' }, 0.9)
      .fromTo(q('.in-link'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.9, stagger: 0.12, ease: 'power2.out' }, 0.9)
      .fromTo(q('.in-node'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.8, stagger: 0.12, ease: 'back.out(1.8)' }, 0.8)
      .fromTo(q('.in-node-label'), { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: 0.5, stagger: 0.12 }, 1.2)
      .fromTo(q('.in-core-text > *'), { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.6, stagger: 0.1 }, 1.3)

    // gentle scroll parallax on the lens
    gsap.fromTo(q('.in-visual svg'), { y: 60, rotate: -4 }, { y: -40, rotate: 0, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top bottom', end: 'bottom top', scrub: 0.6 } })

    const st = gsap.timeline({
      scrollTrigger: {
        trigger: root.current,
        start: 'top 50%',
        end: 'bottom 50%',
        onToggle: (s) => {
          loops.forEach((l) => (s.isActive ? l.play() : l.pause()))
        },
      },
    })
    if (st.scrollTrigger.isActive) loops.forEach((l) => l.play())
  })

  return (
    <section ref={root} id="intro" className="scene intro" data-theme="light" data-scene="3" data-focus={focus || undefined}>
      <div className="intro__bg" aria-hidden="true" />
      <div className="intro__inner">
        <div className="intro__copy">
          <p className="eyebrow in-fade">
            <span className="eyebrow__num">03</span> Introducing Hawa Mode
          </p>
          <KineticText className="in-head" parts={[{ t: 'A smarter way to' }, { t: 'move through your city.', em: true }]} />
          <p className="copy__body in-fade">
            Hawa Mode helps commuters compare possible routes — not only by how long they take, but by how much polluted air they are
            likely to pass through.
          </p>
          <ul className="in-list">
            {FACTORS.map((f, i) => (
              <li
                key={f.k}
                className={`in-item in-fade${focus === f.k ? ' is-on' : ''}`}
                onMouseEnter={() => setFocus(f.k)}
                onMouseLeave={() => setFocus(null)}
                onFocus={() => setFocus(f.k)}
                onBlur={() => setFocus(null)}
                tabIndex={0}
              >
                <span className="in-item__n">0{i + 1}</span>
                <span>
                  <strong>{f.title}</strong>
                  <span>{f.body}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div className="in-visual" aria-hidden="true">
          <svg viewBox="0 0 720 720">
            <circle className="in-ring in-spin" cx={C} cy={C} r="318" fill="none" stroke="var(--gold)" strokeWidth="1.6" strokeDasharray="2 12" strokeLinecap="round" />
            <circle className="in-ring" cx={C} cy={C} r="286" fill="none" stroke="var(--olive-deep)" strokeWidth="1.2" opacity=".4" />
            <circle className="in-ring" cx={C} cy={C} r="196" fill="none" stroke="var(--olive)" strokeWidth="1.4" opacity=".55" />

            {FACTORS.map((f) => {
              const dx = C - f.x
              const dy = C - f.y
              const len = Math.hypot(dx, dy)
              const ex = f.x + (dx / len) * (len - 150)
              const ey = f.y + (dy / len) * (len - 150)
              return <path key={f.k} className={`in-link is-${f.k}`} d={`M${f.x} ${f.y} L${ex} ${ey}`} />
            })}
            {Array.from({ length: FACTORS.length * 2 }).map((_, i) => (
              <circle key={i} className={`in-packet is-${FACTORS[i % FACTORS.length].k}`} r="5" />
            ))}

            <g className="in-core">
              <circle cx={C} cy={C} r="150" fill="var(--olive-deep)" />
              <circle cx={C} cy={C} r="150" fill="none" stroke="var(--gold)" strokeWidth="2" strokeDasharray="1 7" strokeLinecap="round" opacity=".7" />
            </g>
            <path className="in-route" d={ROUTE} fill="none" stroke="var(--terracotta)" strokeWidth="6" strokeLinecap="round" />
            <circle className="in-traveller" r="9" fill="var(--cream)" stroke="var(--terracotta)" strokeWidth="4" />
            <g className="in-end" transform="translate(70 520)">
              <circle r="15" fill="var(--cream)" stroke="var(--olive-deep)" strokeWidth="3" />
              <text className="in-end-t" y="5" textAnchor="middle">A</text>
            </g>
            <g className="in-end" transform="translate(650 210)">
              <circle r="15" fill="var(--gold)" stroke="var(--olive-deep)" strokeWidth="3" />
              <text className="in-end-t" y="5" textAnchor="middle">B</text>
            </g>

            <g className="in-core-text">
              <text className="in-core-k" x={C} y={C - 34} textAnchor="middle">
                Your journey
              </text>
              <text className="in-core-t" x={C} y={C + 8} textAnchor="middle">
                evaluated
              </text>
              <text className="in-core-s" x={C} y={C + 44} textAnchor="middle">
                time · air · timing
              </text>
            </g>

            {FACTORS.map((f) => (
              <g key={f.k} className={`in-node is-${f.k}`} onMouseEnter={() => setFocus(f.k)} onMouseLeave={() => setFocus(null)}>
                <circle cx={f.x} cy={f.y} r="46" className="in-node__disc" />
                <g transform={`translate(${f.x} ${f.y})`}>
                  <Icon k={f.k} />
                </g>
                <text className="in-node-label" x={f.x + f.lx} y={f.y + f.ly} textAnchor={f.anchor}>
                  {f.short}
                </text>
              </g>
            ))}
          </svg>
        </div>
      </div>
    </section>
  )
}
