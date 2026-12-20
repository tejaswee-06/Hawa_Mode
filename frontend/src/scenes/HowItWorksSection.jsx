import { useMemo, useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { setUI } from '../lib/store'
import { seeded } from '../lib/media'
import KineticText from '../components/landing/KineticText'

/*
 * SCENE 04 — How it works. Pinned; four stages are scrubbed by scroll.
 *   01 Enter      → A and B drop onto a road graph, the journey is typed in.
 *   02 Generate   → an A*-style search frontier spreads from A towards B (nodes light up in
 *                   order of distance-so-far + distance-to-go), then three candidate routes draw.
 *   03 Analyse    → an illustrative pollution field appears; each route collects an exposure tag.
 *   04 Recommend  → the lower-exposure route is chosen, the others step back.
 */
const COLS = 9
const ROWS = 6
const X0 = 70
const Y0 = 90
const DX = 82
const DY = 92

const PATHS = {
  fast: [[4, 0], [3, 1], [3, 2], [2, 3], [2, 4], [2, 5], [1, 6], [1, 7], [1, 8]],
  clean: [[4, 0], [3, 0], [2, 1], [1, 2], [0, 3], [0, 4], [0, 5], [0, 6], [0, 7], [1, 8]],
  alt: [[4, 0], [5, 1], [5, 2], [5, 3], [5, 4], [4, 5], [4, 6], [3, 7], [2, 8], [1, 8]],
}
const ROUTE_META = {
  fast: { color: 'var(--gold)', label: 'Fastest', score: 68 },
  clean: { color: 'var(--olive)', label: 'Lower exposure', score: 42 },
  alt: { color: 'var(--sage)', label: 'Alternative', score: 51 },
}

const STEPS = [
  { title: 'Enter your journey', body: 'Choose where you start, where you are going and when you want to leave.' },
  { title: 'Generate alternative routes', body: 'An A* search over the OpenStreetMap road network finds the fastest path and cleaner alternatives.' },
  { title: 'Analyse estimated pollution exposure', body: 'Air-quality and weather data estimate how much PM2.5 each route passes through, over the time you spend on it.' },
  { title: 'Get a route and departure recommendation', body: 'Compare options side by side, with a suggested route and a lower-exposure time to leave.' },
]

function useGraph() {
  return useMemo(() => {
    const r = seeded(19)
    const pos = []
    for (let row = 0; row < ROWS; row++)
      for (let c = 0; c < COLS; c++) pos.push([X0 + c * DX + (r() - 0.5) * 26, Y0 + row * DY + (r() - 0.5) * 22])
    const id = (row, c) => row * COLS + c
    const P = ([row, c]) => pos[id(row, c)]

    const onPath = new Set()
    Object.values(PATHS).forEach((p) => p.forEach((n, i) => i && onPath.add([id(...p[i - 1]), id(...n)].sort().join('-'))))
    const edges = []
    const seen = new Set()
    const add = (a, b) => {
      const k = [a, b].sort().join('-')
      if (seen.has(k)) return
      seen.add(k)
      edges.push([pos[a], pos[b]])
    }
    for (let row = 0; row < ROWS; row++)
      for (let c = 0; c < COLS; c++) {
        if (c < COLS - 1 && r() > 0.12) add(id(row, c), id(row, c + 1))
        if (row < ROWS - 1 && r() > 0.18) add(id(row, c), id(row + 1, c))
      }
    onPath.forEach((k) => {
      const [a, b] = k.split('-').map(Number)
      add(a, b)
    })

    const A = P([4, 0])
    const B = P([1, 8])
    const d = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1])
    // A*-like order: distance from A plus straight-line distance to B
    const order = pos.map((p, i) => ({ i, f: d(A, p) + d(p, B) * 1.15 })).sort((a, b) => a.f - b.f)
    const rank = new Array(pos.length)
    order.forEach((o, k) => (rank[o.i] = k))

    const smooth = (pts) => pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' ')
    const routes = Object.fromEntries(Object.entries(PATHS).map(([k, p]) => [k, { d: smooth(p.map(P)), mid: P(p[Math.floor(p.length / 2)]) }]))

    // illustrative pollution field: heaviest along the busy middle band
    const cells = []
    for (let row = 0; row < ROWS - 1; row++)
      for (let c = 0; c < COLS - 1; c++) {
        const cx = X0 + (c + 0.5) * DX
        const cy = Y0 + (row + 0.5) * DY
        const band = Math.exp(-Math.pow((cy - (Y0 + 2.2 * DY + (c - 4) * -18)) / 120, 2))
        const k = Math.min(1, band * (0.55 + r() * 0.5))
        cells.push([cx, cy, k])
      }
    return { pos, edges, rank, routes, cells, A, B }
  }, [])
}

export default function HowItWorksSection() {
  const root = useRef(null)
  const g = useGraph()

  useScene(root, ({ q, mobile }) => {
    const loops = []
    q('.hw-flow').forEach((el, i) => {
      const keys = ['fast', 'clean', 'alt']
      const path = q(`.hw-route.is-${keys[i % 3]}`)[0]
      const t = gsap.to(el, { motionPath: { path, align: path, alignOrigin: [0.5, 0.5] }, duration: 3.4 + (i % 3) * 0.6, ease: 'none', repeat: -1, paused: true })
      t.progress(((i / 3) | 0) * 0.33)
      loops.push(t)
    })

    const marks = [0.18, 0.38, 0.6, 0.8]
    const tl = gsap.timeline({
      defaults: { ease: 'none' },
      scrollTrigger: {
        id: 'how',
        trigger: root.current,
        start: 'top top',
        end: mobile ? '+=320%' : '+=360%',
        scrub: 0.8,
        pin: true,
        anticipatePin: 1,
        onUpdate: (s) => {
          const p = s.progress
          root.current.dataset.step = p < marks[0] ? 1 : p < marks[1] ? 2 : p < marks[2] ? 3 : 4
          if (s.isActive) setUI({ scene: 4, theme: 'light' })
        },
        onToggle: (s) => loops.forEach((l) => (s.isActive ? l.play() : l.pause())),
      },
    })

    // arrival
    gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 70%', toggleActions: 'play none none reverse' } })
      .fromTo(q('.hw-head .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
      .fromTo(q('.hw-fade'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.06, duration: 0.8 }, 0.2)
      .fromTo(q('.hw-edge'), { drawSVG: '50% 50%' }, { drawSVG: '0% 100%', duration: 0.9, stagger: { amount: 0.8, from: 'random' } }, 0.1)
      .fromTo(q('.hw-node'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.5, stagger: { amount: 0.8, from: 'random' } }, 0.2)

    // 01 enter
    tl.to({}, { duration: 0.4 })
      .fromTo(q('.hw-pin'), { y: -80, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, stagger: 0.2, ease: 'bounce.out' }, 0.2)
      .fromTo(q('.hw-input'), { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.4 }, 0.3)
      .fromTo(q('.hw-input-text'), { clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0% 0 0)', duration: 0.7 }, 0.5)
      // 02 generate
      .to(q('.hw-input'), { opacity: 0, y: -16, duration: 0.3 }, 1.3)
      .fromTo(q('.hw-node'), { fill: '#f3efe4', scale: 1 }, { fill: '#566943', scale: 1.5, duration: 0.15, stagger: 0.012, ease: 'power2.out', immediateRender: false }, 1.3)
      .fromTo(q('.hw-node'), { fill: '#566943', scale: 1.5 }, { fill: '#f3efe4', scale: 1, duration: 0.2, stagger: 0.012, immediateRender: false }, 1.5)
      .fromTo(q('.hw-route.is-fast'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.6 }, 2.0)
      .fromTo(q('.hw-route.is-clean'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.7 }, 2.15)
      .fromTo(q('.hw-route.is-alt'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.7 }, 2.3)
      // 03 analyse
      .fromTo(q('.hw-cell'), { opacity: 0, scale: 0.4, transformOrigin: '50% 50%' }, { opacity: (i, el) => +el.dataset.k, scale: 1, duration: 0.6, stagger: { amount: 0.5, from: 'center' } }, 3.1)
      .fromTo(q('.hw-flow'), { opacity: 0 }, { opacity: 1, duration: 0.3 }, 3.2)
      .fromTo(q('.hw-tag'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.4, stagger: 0.12, ease: 'back.out(2)' }, 3.6)
      // 04 recommend
      .to(q('.hw-route.is-fast, .hw-route.is-alt, .hw-tag.is-fast, .hw-tag.is-alt'), { opacity: 0.22, duration: 0.4 }, 4.5)
      .to(q('.hw-route.is-clean'), { strokeWidth: 11, duration: 0.4 }, 4.5)
      .to(q('.hw-cell'), { opacity: (i, el) => +el.dataset.k * 0.45, duration: 0.4 }, 4.5)
      .fromTo(q('.hw-result'), { opacity: 0, y: 30, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, duration: 0.5, ease: 'back.out(1.6)' }, 4.7)
      .to({}, { duration: 0.8 })

    // rail packet follows overall progress
    tl.fromTo(q('.hw-rail-fill'), { scaleY: 0 }, { scaleY: 1, transformOrigin: '50% 0%', duration: tl.duration() }, 0)

    if (tl.scrollTrigger.isActive) loops.forEach((l) => l.play())
  })

  // nodes rendered in A* rank order so the stagger above follows the search frontier
  const nodes = g.pos.map((p, i) => ({ p, rank: g.rank[i] })).sort((a, b) => a.rank - b.rank)

  return (
    <section ref={root} id="how" className="scene how" data-theme="light" data-scene="4" data-step="1">
      <div className="how__bg" aria-hidden="true" />
      <div className="how__inner">
        <div className="how__copy">
          <p className="eyebrow hw-fade">
            <span className="eyebrow__num">04</span> How it works
          </p>
          <KineticText className="hw-head" parts={[{ t: 'From two places' }, { t: 'to one better choice.', em: true }]} />
          <div className="hw-steps-wrap">
            <span className="hw-rail" aria-hidden="true">
              <span className="hw-rail-fill" />
            </span>
            <ol className="hw-steps">
            {STEPS.map((s, i) => (
              <li key={s.title} className={`hw-step hw-step--${i + 1} hw-fade`}>
                <span className="hw-step__n">0{i + 1}</span>
                <span>
                  <strong>{s.title}</strong>
                  <span>{s.body}</span>
                </span>
              </li>
            ))}
            </ol>
          </div>
        </div>

        <div className="how__visual" aria-hidden="true">
          <svg viewBox="0 0 800 640">
            <defs>
              <radialGradient id="hw-cell-g">
                <stop offset="0" stopColor="var(--terracotta)" stopOpacity=".85" />
                <stop offset="1" stopColor="var(--terracotta)" stopOpacity="0" />
              </radialGradient>
            </defs>
            {g.cells.map(([x, y, k], i) => (
              <circle key={i} className="hw-cell" cx={x} cy={y} r="58" fill="url(#hw-cell-g)" data-k={k.toFixed(2)} opacity="0" />
            ))}
            {g.edges.map(([a, b], i) => (
              <path key={i} className="hw-edge" d={`M${a[0].toFixed(1)} ${a[1].toFixed(1)} L${b[0].toFixed(1)} ${b[1].toFixed(1)}`} />
            ))}
            {Object.entries(g.routes).map(([k, r]) => (
              <path key={k} className={`hw-route is-${k}`} d={r.d} stroke={ROUTE_META[k].color} />
            ))}
            {nodes.map(({ p, rank }) => (
              <circle key={rank} className="hw-node" cx={p[0]} cy={p[1]} r="5" data-rank={rank} />
            ))}
            {Array.from({ length: 9 }).map((_, i) => (
              <circle key={i} className="hw-flow" r="4.5" opacity="0" />
            ))}
            {Object.entries(g.routes).map(([k, r]) => {
              const off = k === 'clean' ? -34 : k === 'alt' ? 34 : -30
              return (
                <g key={k} className={`hw-tag is-${k}`} transform={`translate(${r.mid[0]} ${r.mid[1] + off})`}>
                  <rect x="-58" y="-17" width="116" height="34" rx="17" fill="var(--cream)" stroke={ROUTE_META[k].color} strokeWidth="2.4" />
                  <circle cx="-38" r="7" fill={ROUTE_META[k].color} />
                  <text x="-24" y="5">
                    {ROUTE_META[k].score} <tspan className="hw-tag-s">index</tspan>
                  </text>
                </g>
              )
            })}
            <g transform={`translate(${g.A[0]} ${g.A[1]})`}>
            <g className="hw-pin">
              <path d="M0 0 C-10 -14 -16 -22 -16 -32 A16 16 0 1 1 16 -32 C16 -22 10 -14 0 0 Z" fill="var(--olive-deep)" />
              <text className="hw-pin-t" y="-26" textAnchor="middle">A</text>
            </g>
            </g>
            <g transform={`translate(${g.B[0]} ${g.B[1]})`}>
            <g className="hw-pin">
              <path d="M0 0 C-10 -14 -16 -22 -16 -32 A16 16 0 1 1 16 -32 C16 -22 10 -14 0 0 Z" fill="var(--gold)" stroke="var(--olive-deep)" strokeWidth="2" />
              <text className="hw-pin-t is-dark" y="-26" textAnchor="middle">B</text>
            </g>
            </g>
          </svg>

          <div className="hw-input">
            <span className="hw-input__dot" />
            <span className="hw-input-text">
              Dadar <em>→</em> Bandra · leave at 10:00 AM
            </span>
          </div>

          <div className="hw-result">
            <span className="hw-result__k">Suggested · illustrative</span>
            <strong>Lower-exposure route</strong>
            <span>
              Index 42 vs 68 on the fastest route, for a few extra minutes. Leaving at <b>2:00 PM</b> scores lowest of the next six hours.
            </span>
          </div>
        </div>
      </div>
    </section>
  )
}
