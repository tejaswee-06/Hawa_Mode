import { useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { scrollToTarget } from '../lib/scroll'
import { LINKS } from '../config'
import KineticText from '../components/landing/KineticText'
import Button from '../components/landing/Button'
import { AirParticles, HeroSwarm } from '../components/landing/Atmosphere'
import { LAND, CREEK, PLACES, ROADS, SEA_LINK, JOURNEYS } from '../graphics/mumbai'

/*
 * SCENE 01 — Hero.
 * A stylised Mumbai sits inside a soft "breathing" disc. The road network draws in,
 * journeys flow along it, location pins drop, orbit rings turn and environmental particles
 * (PixelSnow) drift through the whole scene. The hero copy sits on the left; the swarm
 * (SwarmCursor) follows the pointer behind everything and pours around the buttons.
 */
const MAP_T = 'translate(164 120) scale(.62)'
const PINS = ['dadar', 'bandra', 'andheri', 'worli', 'goregaon', 'kurla']
const LABELS = ['dadar', 'bandra', 'andheri', 'worli', 'goregaon', 'parel']

// Floating "air" glyphs around the disc: [x, y, scale, depth, enter dx, dy, mobile]
const WISPS = [
  [112, 250, 1.1, 1.6, -260, -80, true],
  [690, 196, 0.9, 2.0, 240, -200, true],
  [716, 560, 1.2, 1.3, 280, 120, false],
  [92, 600, 0.8, 1.8, -260, 160, true],
  [560, 790, 1, 1.4, 120, 260, false],
]

const Wisp = () => (
  <g fill="none" strokeLinecap="round">
    <path d="M-34 -8 C-20 -20 -6 4 8 -8 S28 -16 34 -12" stroke="var(--olive-deep)" strokeWidth="3" />
    <path d="M-30 6 C-18 -4 -6 16 6 6" stroke="var(--gold)" strokeWidth="3" />
    <circle cx="20" cy="8" r="3.5" fill="var(--terracotta)" stroke="none" />
  </g>
)

const Pin = ({ x, y }) => (
  <g transform={`translate(${x} ${y})`}>
    <path d="M0 0 C-10 -14 -16 -22 -16 -32 A16 16 0 1 1 16 -32 C16 -22 10 -14 0 0 Z" fill="var(--cream)" stroke="var(--olive-deep)" strokeWidth="3" />
    <circle cy="-32" r="6" fill="var(--olive)" />
  </g>
)

export default function HeroSection() {
  const root = useRef(null)

  useScene(root, ({ q, mobile }) => {
    // ---- 1. Opening choreography -------------------------------------------------
    const intro = gsap.timeline({ defaults: { ease: 'expo.out' }, delay: 0.15 })
    intro
      .from(q('.hero__eyebrow'), { y: 20, opacity: 0, duration: 0.9 })
      .fromTo(q('.hero__title .wi'), { yPercent: 118, rotate: 5 }, { yPercent: 0, rotate: 0, duration: 1.4, stagger: 0.07 }, 0.1)
      .from(q('.hm-disc'), { scale: 0, transformOrigin: '50% 50%', duration: 1.6 }, 0.2)
      .fromTo(q('.hm-ring'), { drawSVG: '50% 50%' }, { drawSVG: '0% 100%', duration: 2, stagger: 0.12, ease: 'power2.inOut' }, 0.3)
      .fromTo(q('.hm-coast'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 2.2, ease: 'power2.inOut' }, 0.45)
      .from(q('.hm-land'), { opacity: 0, duration: 1.4 }, 1.1)
      .fromTo(q('.hm-road'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2, stagger: 0.04, ease: 'power2.out' }, 0.9)
      .fromTo(q('.hm-sealink'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.2, ease: 'power2.inOut' }, 1.3)
      .fromTo(q('.hm-journey-base'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.4, stagger: 0.15, ease: 'power2.inOut' }, 1.4)
      .from(q('.hm-pin'), { y: -60, opacity: 0, duration: 0.9, stagger: 0.08, ease: 'bounce.out' }, 1.6)
      .from(q('.hm-label'), { opacity: 0, x: -10, duration: 0.7, stagger: 0.06 }, 1.9)
      .from(q('.hm-wisp-enter'), {
        x: (i, el) => +el.dataset.dx,
        y: (i, el) => +el.dataset.dy,
        rotation: (i) => (i % 2 ? 40 : -40),
        opacity: 0,
        duration: 1.6,
        stagger: 0.08,
      }, 1.0)
      .from(q('.hero__line'), { scaleX: 0, transformOrigin: '0% 50%', duration: 1.2, ease: 'power3.inOut' }, 1.0)
      .from(q('.hero__body, .hero__ctas > *'), { y: 24, opacity: 0, stagger: 0.08, duration: 1 }, 1.0)
      .from(q('.hero__band'), { yPercent: 100, duration: 1.1, ease: 'power4.out' }, 1.3)
      .from(q('.hero__scroll'), { opacity: 0, y: 10, duration: 0.8 }, 1.7)

    // ---- 2. Idle life ---------------------------------------------------------------
    q('.hm-float').forEach((el, i) => {
      gsap.to(el, {
        y: gsap.utils.random(-14, 14),
        rotation: gsap.utils.random(-6, 6),
        duration: gsap.utils.random(2.8, 4.4),
        ease: 'sine.inOut',
        repeat: -1,
        yoyo: true,
        delay: i * 0.2,
      })
    })
    q('.hm-pin-bob').forEach((el, i) => {
      gsap.to(el, { y: -6, duration: 1.6 + (i % 3) * 0.3, ease: 'sine.inOut', repeat: -1, yoyo: true, delay: 2.4 + i * 0.25 })
    })
    // pulse rings around the origin of the featured journey
    gsap.to(q('.hm-pulse'), { attr: { r: 46 }, opacity: 0, duration: 2.2, ease: 'power2.out', repeat: -1, stagger: 1.1, delay: 2.6 })
    // a traveller rides each journey
    q('.hm-rider').forEach((el, i) => {
      const path = q('.hm-journey-base')[i]
      gsap.to(el, {
        motionPath: { path, align: path, alignOrigin: [0.5, 0.5] },
        duration: 5 + i * 1.4,
        ease: 'sine.inOut',
        repeat: -1,
        yoyo: true,
        delay: 2.2 + i * 0.5,
      })
    })

    // ---- 3. Mouse parallax (desktop) -----------------------------------------------
    let onMove
    if (!mobile) {
      const layers = q('.hm-par').map((el) => ({
        x: gsap.quickTo(el, 'x', { duration: 1.1, ease: 'power3' }),
        y: gsap.quickTo(el, 'y', { duration: 1.1, ease: 'power3' }),
        d: +el.dataset.depth || 1,
      }))
      onMove = (e) => {
        const nx = e.clientX / window.innerWidth - 0.5
        const ny = e.clientY / window.innerHeight - 0.5
        layers.forEach((l) => {
          l.x(nx * 24 * l.d)
          l.y(ny * 18 * l.d)
        })
      }
      root.current.addEventListener('pointermove', onMove)
    }

    // ---- 4. Scroll: dive into the city ---------------------------------------------
    // Desktop: the hero stays pinned while scene 02 ripples over it.
    let restoreNext
    if (!mobile) {
      const next = document.getElementById('reality')
      if (next) {
        next.style.marginTop = '-100vh'
        next.style.background = 'transparent'
        restoreNext = () => {
          next.style.marginTop = ''
          next.style.background = ''
        }
      }
    }
    const out = gsap.timeline({
      scrollTrigger: mobile
        ? { trigger: root.current, start: 'top top', end: 'bottom 30%', scrub: 0.8 }
        : { trigger: root.current, start: 'top top', end: '+=180%', scrub: 0.8, pin: true, anticipatePin: 1 },
      defaults: { ease: 'none' },
    })
    out
      .fromTo(q('.hero__copy'), { yPercent: 0, opacity: 1 }, { yPercent: -16, opacity: 0, duration: 1, immediateRender: false }, 0)
      .fromTo(q('.hero__title'), { y: 0 }, { y: -70, duration: 1, immediateRender: false }, 0)
      // zoom towards Dadar–Bandra, where the next scene's story begins
      .to(q('.hm-stage'), { scale: mobile ? 1.5 : 1.9, xPercent: mobile ? 0 : 6, yPercent: mobile ? -6 : -4, transformOrigin: '50% 45%', duration: 1 }, 0)
      .to(q('.hm-ring'), { scale: 1.3, opacity: 0.15, transformOrigin: '50% 50%', duration: 1 }, 0)
      .to(q('.hm-out'), { x: (i, el) => +el.dataset.dx * 1.4, y: (i, el) => +el.dataset.dy * 1.4, opacity: 0, duration: 1 }, 0)
      .to(q('.hm-dim'), { opacity: 0.25, duration: 0.8 }, 0.1)
      .to(q('.hero__band-track'), { xPercent: -18, duration: 1 }, 0)
      .to(q('.hero__scroll'), { opacity: 0, duration: 0.2 }, 0)
    if (!mobile) out.to({}, { duration: 1.1 })

    return () => {
      restoreNext?.()
      if (onMove) root.current?.removeEventListener('pointermove', onMove)
    }
  })

  return (
    <section ref={root} id="top" className="scene hero" data-theme="light" data-scene="1">
      <div className="scene-bg hero__bg" aria-hidden="true">
        <div className="hero__contours" />
      </div>

      <HeroSwarm>
        <AirParticles tone="light" className="hero__air" />

        <div className="hero__visual" aria-hidden="true">
          <svg className="hm-stage" viewBox="0 0 800 860" preserveAspectRatio="xMidYMid meet">
            <defs>
              <radialGradient id="hm-disc-fill" cx="45%" cy="40%" r="70%">
                <stop offset="0" stopColor="#f6f2e8" />
                <stop offset="1" stopColor="#dfd6c0" />
              </radialGradient>
              <pattern id="hm-sea" width="18" height="12" patternUnits="userSpaceOnUse">
                <path d="M0 8 q4.5 -4 9 0 t9 0" fill="none" stroke="var(--sage)" strokeWidth="1.2" opacity=".55" />
              </pattern>
              <clipPath id="hm-disc-clip">
                <circle cx="400" cy="430" r="318" />
              </clipPath>
            </defs>

            <circle className="hm-ring hm-ring--a" cx="400" cy="430" r="384" fill="none" stroke="var(--olive-deep)" strokeWidth="1.3" opacity=".45" />
            <g className="hm-spin">
              <circle className="hm-ring" cx="400" cy="430" r="352" fill="none" stroke="var(--gold)" strokeWidth="1.6" strokeDasharray="2 10" strokeLinecap="round" />
              <circle cx="400" cy="78" r="6" fill="var(--gold)" />
            </g>
            <circle className="hm-disc" cx="400" cy="430" r="318" fill="url(#hm-disc-fill)" stroke="var(--olive-deep)" strokeWidth="1.4" strokeOpacity=".3" />

            <g clipPath="url(#hm-disc-clip)">
              <rect className="hm-dim" x="60" y="100" width="680" height="680" fill="url(#hm-sea)" />
              <g className="hm-par" data-depth="0.35">
                <g transform={MAP_T}>
                  <path className="hm-land" d={LAND} fill="var(--beige)" />
                  <path className="hm-coast" d={LAND} fill="none" stroke="var(--olive-deep)" strokeWidth="2.6" strokeLinejoin="round" />
                  <path className="hm-dim" d={CREEK} fill="none" stroke="var(--sage)" strokeWidth="5" strokeLinecap="round" opacity=".7" />
                  <g className="hm-dim" fill="none" stroke="var(--olive-deep)" strokeLinecap="round" opacity=".42">
                    {ROADS.map((d) => (
                      <path key={d} className="hm-road" d={d} strokeWidth="3" />
                    ))}
                  </g>
                  <path className="hm-sealink" d={SEA_LINK} fill="none" stroke="var(--olive-deep)" strokeWidth="3" strokeDasharray="1 7" strokeLinecap="round" />
                  {JOURNEYS.map((j) => (
                    <g key={j.id}>
                      <path className="hm-journey-base" d={j.d} fill="none" stroke={j.color} strokeWidth="7" strokeLinecap="round" opacity=".9" />
                      <path className="hm-journey-flow" d={j.d} fill="none" stroke="var(--cream)" strokeWidth="2.4" strokeLinecap="round" strokeDasharray="4 16" />
                    </g>
                  ))}
                  {JOURNEYS.map((j) => (
                    <circle key={`r${j.id}`} className="hm-rider" r="9" fill="var(--cream)" stroke={j.color} strokeWidth="4" />
                  ))}
                  <circle className="hm-pulse" cx={PLACES.dadar.x} cy={PLACES.dadar.y} r="12" fill="none" stroke="var(--olive)" strokeWidth="3" opacity=".8" />
                  <circle className="hm-pulse" cx={PLACES.dadar.x} cy={PLACES.dadar.y} r="12" fill="none" stroke="var(--gold)" strokeWidth="2" opacity=".8" />
                  {LABELS.map((k) => (
                    <text key={k} className="hm-label" x={PLACES[k].x + 22} y={PLACES[k].y + 8}>
                      {PLACES[k].label}
                    </text>
                  ))}
                  {PINS.map((k) => (
                    <g key={k} className="hm-pin">
                      <g className="hm-pin-bob">
                        <Pin x={PLACES[k].x} y={PLACES[k].y} />
                      </g>
                    </g>
                  ))}
                </g>
              </g>
            </g>

            <g className="hm-orbit">
              <circle cx="400" cy="46" r="7" fill="var(--terracotta)" />
              <circle cx="784" cy="430" r="5" fill="var(--olive-deep)" />
              <circle cx="16" cy="430" r="5" fill="var(--gold)" />
            </g>

            {WISPS.map(([x, y, s, depth, dx, dy, onMobile], i) => (
              <g key={i} className={`hm-out${onMobile ? '' : ' hide-mobile'}`} data-dx={dx} data-dy={dy}>
                <g className="hm-par" data-depth={depth}>
                  <g className="hm-float">
                    <g className="hm-wisp-enter" data-dx={dx} data-dy={dy}>
                      <g transform={`translate(${x} ${y}) scale(${s})`}>
                        <Wisp />
                      </g>
                    </g>
                  </g>
                </g>
              </g>
            ))}

            <g className="hm-out hm-card" data-dx="220" data-dy="80">
              <g className="hm-par" data-depth="1.2">
                <g className="hm-float">
                  <g transform="translate(560 640)">
                    <rect width="196" height="74" rx="18" fill="var(--cream)" stroke="var(--olive-deep)" strokeWidth="1.6" />
                    <circle cx="30" cy="37" r="11" fill="var(--olive)" />
                    <path d="M25 37l4 4 7-8" fill="none" stroke="var(--cream)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
                    <text className="hm-card-t" x="52" y="33">Lower exposure</text>
                    <text className="hm-card-s" x="52" y="54">route suggested</text>
                  </g>
                </g>
              </g>
            </g>
          </svg>
        </div>

        <div className="hero__copy">
          <p className="eyebrow hero__eyebrow">
            <span className="eyebrow__dot" />
            Travel smarter. Breathe better.
          </p>
          <KineticText
            as="h1"
            className="hero__title"
            parts={[{ t: "Don't just find the" }, { t: 'fastest route.' }, { br: true }, { t: 'Find a better way to breathe.', em: true }]}
          />
          <span className="hero__line" aria-hidden="true" />
          <p className="hero__body">
            <strong>Your journey deserves cleaner choices.</strong> Hawa Mode compares routes across Mumbai by estimated travel time and
            estimated PM2.5 exposure — so the next trip is a more informed one.
          </p>
          <div className="hero__ctas">
            <Button variant="solid" href={LINKS.app}>
              Plan your journey
            </Button>
            <Button variant="ghost" onClick={() => scrollToTarget('how')}>
              Discover how it works
            </Button>
          </div>
        </div>
      </HeroSwarm>

      <div className="hero__scroll" aria-hidden="true">
        <span className="hero__scroll-line" />
        Scroll into the city
      </div>

      <div className="hero__band" role="marquee" aria-label="Built for Mumbai commuters">
        <div className="hero__band-track" aria-hidden="true">
          {Array.from({ length: 3 }).map((_, k) => (
            <span key={k}>
              Dadar <i>✺</i> Bandra <i>✺</i> Mahim <i>✺</i> Worli <i>✺</i> Andheri <i>✺</i> Goregaon <i>✺</i> Kurla <i>✺</i> Every commute, a cleaner choice <i>✺</i>
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}
