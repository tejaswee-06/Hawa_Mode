import { useRef } from 'react'
import { Link } from 'react-router-dom'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { Card, Chip, PageHead, Stagger } from '../components/app/ui'

const PILLARS = [
  ['Smarter routes', 'Compare more than one way through the city, not only the quickest one.'],
  ['Air awareness', 'See an estimate of the fine-particle pollution you would pass through on each route.'],
  ['Better timing', 'Compare the next six departure times for the same trip and spot a lower-exposure window.'],
]

const STEPS = [
  ['Enter your journey', 'Origin, destination and departure time. The server snaps each point to the nearest road in the corridor graph.'],
  ['Generate routes', 'Two A* searches run over the OpenStreetMap drive network: one minimises travel time, one minimises estimated exposure.'],
  ['Analyse exposure', 'Each road segment gets a PM2.5 estimate from the Open-Meteo / CAMS model and a road-type multiplier, looked up at the time you would reach it.'],
  ['Get a recommendation', 'Hawa Mode only calls a route “lower exposure” when the difference is bigger than the 10% uncertainty band, then scores six departure windows.'],
]

const STACK = [
  ['Interface', 'React 19 · Vite · React Router · GSAP + ScrollTrigger · Lenis · Leaflet', 'built'],
  ['API', 'Python · FastAPI · pydantic', 'built'],
  ['Routing', 'A* with admissible heuristics, checked against Dijkstra · NetworkX', 'built'],
  ['Road data', 'OpenStreetMap drive network via OSMnx (GeoPandas, Shapely, pyproj)', 'built'],
  ['Environmental data', 'Open-Meteo Air Quality (CAMS) + Weather APIs, hourly ingestion, SQLite snapshot store', 'built'],
  ['Forecast intelligence', 'CPCB-trained HistGradientBoosting station forecaster vs persistence (chronological, rolling-origin, promotion gates); used live only with fresh station data', 'built'],
  ['Explanations', 'Amazon Bedrock grounded advisory with a validator and a deterministic fallback', 'built'],
  ['Voice assistant', 'ElevenLabs Agents: 17 client tools operate the whole site; agent configured automatically from the API key + agent ID', 'needs setup'],
  ['Cloud', 'AWS ap-south-1: Amplify, API Gateway, Lambda, EventBridge, S3, DynamoDB, CloudWatch, Bedrock — SAM template validated, not deployed yet', 'planned'],
]

function AStarDiagram() {
  const ref = useRef(null)
  useScene(ref, ({ q }) => {
    gsap
      .timeline({ scrollTrigger: { trigger: ref.current, start: 'top 80%' } })
      .fromTo(q('.ad-edge'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.6, stagger: 0.02 })
      .fromTo(q('.ad-node'), { attr: { r: 0 } }, { attr: { r: 5 }, duration: 0.4, stagger: 0.02 }, 0.2)
      .fromTo(q('.ad-fast'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1 }, 0.8)
      .fromTo(q('.ad-clean'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2 }, 1.1)
  })
  const nodes = []
  for (let r = 0; r < 4; r++) for (let c = 0; c < 7; c++) nodes.push([50 + c * 90, 40 + r * 70])
  const edges = []
  nodes.forEach(([x, y], i) => {
    if (i % 7 < 6) edges.push([x, y, nodes[i + 1][0], nodes[i + 1][1]])
    if (i < 21) edges.push([x, y, nodes[i + 7][0], nodes[i + 7][1]])
  })
  return (
    <svg ref={ref} className="astar" viewBox="0 0 640 290" role="img" aria-label="Two A* searches over a road grid: a fastest path through the middle and a lower-exposure path along quieter roads">
      <rect x="230" y="90" width="230" height="110" rx="40" className="ad-haze" />
      {edges.map(([a, b, c, d], i) => (
        <line key={i} className="ad-edge" x1={a} y1={b} x2={c} y2={d} />
      ))}
      <polyline className="ad-fast" points="50,180 140,180 230,180 320,180 410,180 500,180 590,110" />
      <polyline className="ad-clean" points="50,180 50,250 140,250 230,250 320,250 410,250 500,250 590,250 590,110" />
      {nodes.map(([x, y], i) => (
        <circle key={i} className="ad-node" cx={x} cy={y} r="5" />
      ))}
      <circle cx="50" cy="180" r="11" fill="var(--olive-deep)" />
      <circle cx="590" cy="110" r="11" fill="var(--gold)" stroke="var(--olive-deep)" strokeWidth="2" />
      <text className="ad-t" x="345" y="85" textAnchor="middle">
        busier roads · higher multiplier
      </text>
    </svg>
  )
}

export default function AboutPage() {
  return (
    <div className="page page--about">
      <PageHead eyebrow="The idea behind Hawa Mode" title="Don't just find the fastest route." em="Find a better way to breathe.">
        Hawa Mode helps commuters compare routes using travel time and estimated air-quality exposure, so they can make more informed travel decisions.
      </PageHead>

      <Stagger className="grid grid--3">
        {PILLARS.map(([t, d]) => (
          <Card key={t} title={t}>
            <p>{d}</p>
          </Card>
        ))}
      </Stagger>

      <section className="about-sec">
        <h2 className="section-title">Why commuting and air pollution belong together</h2>
        <div className="prose">
          <p>
            Air quality is not the same everywhere or at every hour. Busy arterial roads and junctions usually carry more traffic emissions than quieter
            residential streets, and pollution levels change through the day with traffic and weather.
          </p>
          <p>
            Your exposure on a trip depends on both: how polluted the air is along the way <em>and</em> how long you spend in it. That is why Hawa Mode measures
            routes with a concentration-time index in <strong>µg·h/m³</strong> — not the PM2.5 concentration alone, which is in <strong>µg/m³</strong>.
          </p>
        </div>
      </section>

      <section className="about-sec">
        <h2 className="section-title">How Hawa Mode works</h2>
        <Stagger as="ol" className="steps4">
          {STEPS.map(([t, d], i) => (
            <li key={t}>
              <span className="steps4__n">0{i + 1}</span>
              <strong>{t}</strong>
              <p>{d}</p>
            </li>
          ))}
        </Stagger>
      </section>

      <section className="about-sec grid grid--2">
        <Card title="The A* routing engine, simply">
          <AStarDiagram />
          <p>
            A* explores the road graph from your origin, always expanding the most promising road next: the cost so far plus an optimistic guess of the cost
            still to go. For the fastest route the guess is the straight-line distance at the top speed; for the lowest-exposure route it is that time multiplied
            by the lowest PM2.5 value in the area. Both guesses never overestimate, so A* returns the true optimum — and the team checks this against Dijkstra.
          </p>
        </Card>
        <Card title="Environmental inputs and their limits">
          <ul className="ticks">
            <li>PM2.5, temperature, humidity, wind and pressure from Open-Meteo, fetched every hour by the server.</li>
            <li>The air-quality model (CAMS global) has a grid of about 45 km and 3-hourly native steps served hourly. One cell can cover the whole corridor.</li>
            <li>Road-type multipliers (1.40 / 1.15 / 0.95 / 0.75) are declared heuristics, not measured emission factors.</li>
            <li>Travel times are modelled free-flow times, not live traffic.</li>
            <li>Missing data is never treated as zero: a conservative fallback is used, flagged and excluded from coverage.</li>
            <li>The exposure index is a comparative estimate. It is not an inhaled dose and not a health-risk assessment.</li>
          </ul>
        </Card>
      </section>

      <section className="about-sec">
        <h2 className="section-title">Technology</h2>
        <table className="tbl tbl--stack">
          <thead>
            <tr>
              <th>Part</th>
              <th>What it uses</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {STACK.map(([p, w, s]) => (
              <tr key={p}>
                <td>{p}</td>
                <td>{w}</td>
                <td>
                  <Chip tone={s === 'built' ? 'olive' : s === 'planned' ? 'gold' : 'terracotta'}>
                    {s === 'built' ? 'Built & tested locally' : s === 'planned' ? 'Planned, not live' : 'Needs an ElevenLabs key'}
                  </Chip>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted small">
          Team TwoPointers — routing, A*, exposure and API: Tejaswee Rajput · OSM graph, Open-Meteo ingestion and AWS pipeline: Rahul Sharma · frontend: Sohana
          Pilli · forecasting, departure scoring and benchmark: Shreya Dubey.
        </p>
      </section>

      <div className="cta-band">
        <h2>
          Every journey leaves an impact. <em>Make your next one a more informed one.</em>
        </h2>
        <Link className="abtn abtn--gold abtn--lg" to="/app">
          Plan your journey →
        </Link>
      </div>
    </div>
  )
}
