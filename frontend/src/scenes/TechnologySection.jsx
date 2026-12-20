import { useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { useOrientation } from '../lib/media'
import { rippleWipe } from '../lib/transitions'
import KineticText from '../components/landing/KineticText'
import SceneBg from '../components/landing/SceneBg'

/*
 * SCENE 08 — Technology. The real stack, drawn as a live system.
 * Status chips follow the project's actual state: the backend modules are built and tested
 * locally; AWS deployment is planned and not live. Nothing planned is shown as running.
 */
const NODES = {
  ui: { t: 'Interface', s: 'React · Vite', status: null },
  api: { t: 'Python API', s: 'FastAPI · /docs', status: 'built' },
  route: { t: 'A* routing engine', s: 'Fastest + cleanest paths', status: 'built' },
  score: { t: 'Exposure scoring', s: 'µg·h/m³ · 6 departure slots', status: 'built' },
  osm: { t: 'OpenStreetMap', s: 'Road network graph', status: 'built' },
  meteo: { t: 'Open-Meteo', s: 'Air quality + weather', status: 'built' },
  store: { t: 'Local storage', s: 'SQLite + files', status: 'built' },
  ml: { t: 'ML evaluation', s: 'Forecast benchmarking', status: 'built' },
  aws: { t: 'AWS · ap-south-1', s: 'Mumbai region', status: 'planned' },
}

const LAYOUT = {
  landscape: {
    vb: '0 0 1400 760',
    w: 236,
    h: 88,
    pos: { ui: [140, 380], api: [470, 380], route: [820, 200], score: [820, 560], osm: [1200, 110], meteo: [1200, 320], store: [1200, 520], ml: [1200, 690], aws: [470, 640] },
  },
  portrait: {
    vb: '0 0 720 1360',
    w: 300,
    h: 96,
    pos: { ui: [360, 80], api: [360, 270], aws: [610, 270], route: [190, 480], score: [530, 480], osm: [190, 690], meteo: [530, 690], store: [530, 900], ml: [530, 1100] },
  },
}

const EDGES = [
  ['ui', 'api'],
  ['api', 'route'],
  ['api', 'score'],
  ['osm', 'route'],
  ['route', 'score'],
  ['meteo', 'store'],
  ['store', 'score'],
  ['store', 'ml'],
  ['aws', 'api', 'planned'],
]

const curveBetween = ([x1, y1], [x2, y2], portrait) => {
  if (portrait || Math.abs(x1 - x2) < 40) {
    const my = (y1 + y2) / 2
    return `M${x1} ${y1} C${x1} ${my} ${x2} ${my} ${x2} ${y2}`
  }
  const mx = (x1 + x2) / 2
  return `M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`
}

const ENDPOINTS = ['POST /route/compare', 'GET /forecast/status', 'GET /benchmark']

export default function TechnologySection() {
  const root = useRef(null)
  const o = useOrientation()
  const L = LAYOUT[o]
  const portrait = o === 'portrait'

  useScene(
    root,
    ({ q }) => {
      rippleWipe(root.current)
      const loops = []
      q('.tc-packet').forEach((el, i) => {
        const path = q('.tc-edge.is-live')[i % q('.tc-edge.is-live').length]
        const t = gsap.to(el, { motionPath: { path, align: path, alignOrigin: [0.5, 0.5] }, duration: 2.4, ease: 'power1.inOut', repeat: -1, repeatDelay: 0.6, paused: true })
        t.progress((i * 0.29) % 1)
        loops.push(t)
      })
      loops.push(gsap.to(q('.tc-node.is-built .tc-glow'), { opacity: 0.55, duration: 1.6, yoyo: true, repeat: -1, stagger: 0.3, ease: 'sine.inOut', paused: true }))

      gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 50%', toggleActions: 'play none none reverse' } })
        .fromTo(q('.tc-head .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
        .fromTo(q('.tc-fade'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.07, duration: 0.8 }, 0.2)
        .fromTo(q('.tc-node'), { opacity: 0, scale: 0.8, transformOrigin: '50% 50%' }, { opacity: 1, scale: 1, duration: 0.8, stagger: 0.09, ease: 'back.out(1.6)' }, 0.3)
        .fromTo(q('.tc-edge'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.9, stagger: 0.08, ease: 'power2.inOut' }, 0.7)
        .fromTo(q('.tc-endpoint'), { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.6, stagger: 0.08 }, 1.2)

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
    },
    [o]
  )

  return (
    <section ref={root} id="technology" className="scene tech" data-theme="dark" data-scene="8">
      <SceneBg className="tech__bg">
        <div className="tech__grid" />
      </SceneBg>
      <div className="tech__inner">
        <div className="tech__copy">
          <p className="eyebrow tc-fade">
            <span className="eyebrow__num">08</span> Technology
          </p>
          <KineticText className="tc-head" parts={[{ t: 'Open data,' }, { t: 'careful engineering.', em: true }]} />
          <p className="copy__body tc-fade">
            A Python backend searches the OpenStreetMap road network with A*, scores every candidate route against Open-Meteo air-quality
            and weather data, and compares six departure windows. Both route searches are checked against Dijkstra&apos;s algorithm.
          </p>
          <ul className="tc-legend tc-fade">
            <li>
              <i className="is-built" /> Built &amp; tested locally
            </li>
            <li>
              <i className="is-planned" /> Planned — not live yet
            </li>
          </ul>
        </div>

        <div className="tech__visual">
          <svg viewBox={L.vb} role="img" aria-label="Architecture: the React interface calls a FastAPI backend, which runs an A* routing engine on an OpenStreetMap road graph and an exposure scoring module fed by Open-Meteo data held in local storage, with an ML evaluation pipeline. AWS deployment in the Mumbai region is planned.">
            {EDGES.map(([a, b, kind]) => (
              <path key={`${a}${b}`} className={`tc-edge ${kind === 'planned' ? 'is-planned' : 'is-live'}`} d={curveBetween(L.pos[a], L.pos[b], portrait)} />
            ))}
            {Array.from({ length: 12 }).map((_, i) => (
              <circle key={i} className="tc-packet" r="5" />
            ))}
            {Object.entries(NODES).map(([k, n]) => {
              const [cx, cy] = L.pos[k]
              const w = k === 'aws' && portrait ? 170 : L.w
              return (
                <g key={k} className={`tc-node is-${n.status || 'plain'}`} transform={`translate(${cx - w / 2} ${cy - L.h / 2})`}>
                  <rect className="tc-glow" x="-6" y="-6" width={w + 12} height={L.h + 12} rx="26" />
                  <rect className="tc-box" width={w} height={L.h} rx="20" />
                  <text className="tc-t" x="22" y={L.h / 2 - 4}>
                    {n.t}
                  </text>
                  <text className="tc-s" x="22" y={L.h / 2 + 22}>
                    {n.s}
                  </text>
                  {n.status && <circle className={`tc-dot is-${n.status}`} cx={w - 22} cy="22" r="6" />}
                </g>
              )
            })}
          </svg>
          <div className="tc-endpoints">
            {ENDPOINTS.map((e) => (
              <code key={e} className="tc-endpoint">
                {e}
              </code>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
