import { useRef, useState } from 'react'
import { gsap, ScrollTrigger } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { LINKS } from '../config'
import KineticText from '../components/landing/KineticText'
import Button from '../components/landing/Button'

/*
 * SCENE 05 — Route comparison, shown the way the product shows it.
 * A Dadar → Bandra sample journey with three alternatives. Pick a card and the map follows.
 * Values are the illustrative ones from the Hawa Mode blueprint, labelled as such on screen.
 */
const ROUTES = [
  {
    k: 'fast',
    letter: 'A',
    tag: 'Fastest',
    name: 'Main road',
    min: 24,
    km: 8.2,
    index: 68,
    color: 'var(--gold)',
    d: 'M560 470 C520 424 470 402 424 364 S338 286 316 236 S300 138 300 92',
    why: 'Quickest of the three, but it follows busier roads, so its estimated exposure is the highest (index 68).',
  },
  {
    k: 'clean',
    letter: 'B',
    tag: 'Lower exposure',
    name: 'Alternative road',
    min: 31,
    km: 9.5,
    index: 42,
    color: 'var(--olive)',
    d: 'M560 470 C626 404 646 322 604 252 S506 184 432 152 S342 112 300 92',
    why: 'Lowest estimated exposure of the three (index 42 vs 68), for about 7 minutes more than the fastest route.',
  },
  {
    k: 'alt',
    letter: 'C',
    tag: 'Alternative',
    name: 'Inner roads',
    min: 35,
    km: 10.1,
    index: 51,
    color: 'var(--sage)',
    d: 'M560 470 C482 484 384 472 326 424 S240 334 268 262 S292 152 300 92',
    why: 'A middle ground on exposure (index 51), but the longest trip at about 35 minutes.',
  },
]

const STREETS = (() => {
  const out = []
  for (let i = 0; i < 9; i++) out.push(`M${200 + i * 64} 0 L${170 + i * 66} 540`)
  for (let j = 0; j < 8; j++) out.push(`M120 ${40 + j * 70} L720 ${20 + j * 72}`)
  return out
})()

export default function RouteShowcaseSection() {
  const root = useRef(null)
  const [sel, setSel] = useState('clean')
  const current = ROUTES.find((r) => r.k === sel)

  useScene(root, ({ q }) => {
    const loops = []
    q('.sc-rider').forEach((el, i) => {
      const path = q('.sc-route')[i]
      loops.push(gsap.to(el, { motionPath: { path, align: path, alignOrigin: [0.5, 0.5] }, duration: 6 + i, ease: 'none', repeat: -1, paused: true }))
    })

    gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 62%', toggleActions: 'play none none reverse' } })
      .fromTo(q('.sc-head .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, stagger: 0.05, duration: 1.1, ease: 'expo.out' }, 0)
      .fromTo(q('.sc-fade'), { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.07, duration: 0.8 }, 0.2)
      .fromTo(q('.sc-window'), { opacity: 0, y: 80, rotateX: 14, transformPerspective: 1400, transformOrigin: '50% 100%' }, { opacity: 1, y: 0, rotateX: 0, duration: 1.4, ease: 'expo.out' }, 0.2)
      .fromTo(q('.sc-street'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1, stagger: 0.03 }, 0.5)
      .fromTo(q('.sc-water'), { opacity: 0 }, { opacity: 1, duration: 1 }, 0.5)
      .fromTo(q('.sc-route'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.6, stagger: 0.25, ease: 'power2.inOut' }, 0.9)
      .fromTo(q('.sc-pin'), { y: -50, opacity: 0 }, { y: 0, opacity: 1, duration: 0.8, stagger: 0.2, ease: 'bounce.out' }, 1.1)
      .fromTo(q('.sc-label'), { opacity: 0 }, { opacity: 1, duration: 0.6, stagger: 0.05 }, 1.4)
      .fromTo(q('.sc-card'), { opacity: 0, x: 40 }, { opacity: 1, x: 0, duration: 0.8, stagger: 0.12 }, 1.0)
      .fromTo(q('.sc-bar-fill'), { scaleX: 0 }, { scaleX: (i, el) => +el.dataset.k, transformOrigin: '0% 50%', duration: 1.2, stagger: 0.1 }, 1.3)
      .fromTo(q('.sc-why, .sc-foot'), { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 0.8, stagger: 0.1 }, 1.8)

    const counters = gsap.timeline({ paused: true })
    q('.sc-num').forEach((el, i) => {
      const to = +el.dataset.to
      const dec = el.dataset.dec ? 1 : 0
      const o = { v: 0 }
      counters.to(o, { v: to, duration: 1.4, ease: 'power2.out', onUpdate: () => (el.textContent = o.v.toFixed(dec)) }, i * 0.04)
      // start from zero only if the visitor has not reached this section yet
      if (root.current.getBoundingClientRect().top > window.innerHeight * 0.62) el.textContent = (0).toFixed(dec)
    })
    ScrollTrigger.create({
      trigger: root.current,
      start: 'top 62%',
      onEnter: () => counters.delay(1.2).restart(true),
      onLeaveBack: () => counters.pause(0),
    })

    gsap.fromTo(q('.sc-window'), { y: 40 }, { y: -30, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top bottom', end: 'bottom top', scrub: 0.6 } })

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
    <section ref={root} id="routes" className="scene showcase" data-theme="light" data-scene="5" data-sel={sel}>
      <div className="showcase__bg" aria-hidden="true" />
      <div className="showcase__head">
        <p className="eyebrow sc-fade">
          <span className="eyebrow__num">05</span> Route comparison
        </p>
        <KineticText className="sc-head" parts={[{ t: 'Same trip.' }, { t: 'Three ways to breathe.', em: true }]} />
        <p className="copy__body sc-fade">Choose a route to see where it goes and why Hawa Mode suggests what it does.</p>
      </div>

      <div className="sc-window">
        <div className="sc-bar">
          <span className="sc-dots" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          <span className="sc-bar__title">Your route options</span>
          <span className="chip chip--terracotta">Illustrative demo</span>
        </div>

        <div className="sc-body">
          <div className="sc-map">
            <div className="sc-trip">
              <span>
                <small>From</small>Dadar, Mumbai
              </span>
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M4 12h15M13 6l6 6-6 6" />
              </svg>
              <span>
                <small>To</small>Bandra, Mumbai
              </span>
              <span className="sc-trip__when">
                <small>Departure</small>Today · 10:00 AM
              </span>
            </div>
            <svg viewBox="0 0 720 540" role="img" aria-label={`Schematic map of three routes from Dadar to Bandra. ${current.tag} route highlighted.`}>
              <defs>
                <pattern id="sc-wave" width="22" height="14" patternUnits="userSpaceOnUse">
                  <path d="M0 9 q5.5 -5 11 0 t11 0" fill="none" stroke="var(--sage)" strokeWidth="1.3" opacity=".6" />
                </pattern>
              </defs>
              <rect width="720" height="540" fill="var(--cream)" />
              <g className="sc-streets">
                {STREETS.map((d) => (
                  <path key={d} className="sc-street" d={d} />
                ))}
              </g>
              <g className="sc-water">
                <path d="M0 0 H212 C190 82 244 142 222 212 C200 272 120 302 140 362 C152 404 90 432 0 444 Z" fill="#dfe0cf" />
                <path d="M0 0 H212 C190 82 244 142 222 212 C200 272 120 302 140 362 C152 404 90 432 0 444 Z" fill="url(#sc-wave)" />
                <path d="M182 252 C262 240 332 272 422 252 C502 234 562 252 720 232" fill="none" stroke="#cfd3bd" strokeWidth="16" strokeLinecap="round" />
              </g>
              <rect x="470" y="372" width="82" height="58" rx="18" fill="#dcdcc2" />
              <text className="sc-label sc-label--water" x="58" y="150">
                Mahim Bay
              </text>
              <text className="sc-label sc-label--water" x="560" y="222">
                Mithi River
              </text>
              <text className="sc-label sc-label--soft" x="511" y="406" textAnchor="middle">
                Shivaji Park
              </text>
              <text className="sc-label sc-label--soft" x="276" y="392">
                Mahim
              </text>

              {ROUTES.map((r) => (
                <path key={r.k} className={`sc-route is-${r.k}`} d={r.d} stroke={r.color} />
              ))}
              {ROUTES.map((r) => (
                <circle key={r.k} className={`sc-rider is-${r.k}`} r="8" fill="var(--cream)" stroke={r.color} strokeWidth="4" />
              ))}

              <g transform="translate(560 470)">
                <g className="sc-pin">
                  <circle r="16" fill="var(--olive-deep)" />
                  <circle r="6" fill="var(--cream)" />
                </g>
              </g>
              <g transform="translate(300 92)">
                <g className="sc-pin">
                  <path d="M0 0 C-11 -15 -18 -24 -18 -35 A18 18 0 1 1 18 -35 C18 -24 11 -15 0 0 Z" fill="var(--terracotta)" />
                  <circle cy="-35" r="6.5" fill="var(--cream)" />
                </g>
              </g>
              <text className="sc-label sc-label--place" x="586" y="478">
                Dadar
              </text>
              <text className="sc-label sc-label--place" x="324" y="64">
                Bandra
              </text>
              <g className="sc-label" transform="translate(672 56)">
                <circle r="20" fill="none" stroke="var(--olive-deep)" strokeWidth="1.4" opacity=".5" />
                <path d="M0 -13 L6 6 L0 2 L-6 6 Z" fill="var(--olive-deep)" />
                <text className="sc-compass" y="38" textAnchor="middle">
                  N
                </text>
              </g>
            </svg>
            <p className="sc-map-note">Schematic route map · not to scale</p>
          </div>

          <div className="sc-panel">
            <div className="sc-cards" role="radiogroup" aria-label="Route options">
              {ROUTES.map((r) => (
                <button
                  key={r.k}
                  type="button"
                  role="radio"
                  aria-checked={sel === r.k}
                  className={`sc-card is-${r.k}${sel === r.k ? ' is-on' : ''}`}
                  onClick={() => setSel(r.k)}
                  onMouseEnter={() => setSel(r.k)}
                >
                  <span className="sc-card__top">
                    <span className="sc-card__tag">{r.tag}</span>
                    <span className="sc-card__name">
                      Route {r.letter} · {r.name}
                    </span>
                  </span>
                  <span className="sc-card__stats">
                    <span>
                      <b>
                        <span className="sc-num" data-to={r.min}>
                          {r.min}
                        </span>
                        <small> min</small>
                      </b>
                      <i>Travel time</i>
                    </span>
                    <span>
                      <b>
                        <span className="sc-num" data-to={r.km} data-dec="1">
                          {r.km}
                        </span>
                        <small> km</small>
                      </b>
                      <i>Distance</i>
                    </span>
                    <span>
                      <b>
                        <span className="sc-num" data-to={r.index}>
                          {r.index}
                        </span>
                        <small>*</small>
                      </b>
                      <i>Exposure index</i>
                    </span>
                  </span>
                  <span className="sc-bar-track" aria-hidden="true">
                    <span className="sc-bar-fill" data-k={(r.index / 100).toFixed(2)} />
                  </span>
                </button>
              ))}
            </div>

            <div className="sc-why" aria-live="polite">
              <span className="sc-why__k">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <path d="M5 19c8 0 14-6 14-14-8 0-14 6-14 14zm0 0l7-7" />
                </svg>
                {sel === 'clean' ? 'Hawa Mode suggestion' : 'About this route'}
              </span>
              <strong>{sel === 'clean' ? 'Consider Route B' : `Route ${current.letter} · ${current.tag}`}</strong>
              <p>{current.why}</p>
              <small>Your route choice is always yours.</small>
            </div>

            <div className="sc-cta sc-fade">
              <Button variant="solid" href={LINKS.app}>
                Compare your own route
              </Button>
            </div>
          </div>
        </div>
      </div>

      <p className="sc-foot">
        *Exposure index values are illustrative comparison scores, not measured concentrations or medical risk estimates. Demo values,
        not live backend output.
      </p>
    </section>
  )
}
