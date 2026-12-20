import { useMemo, useRef } from 'react'
import { gsap } from '../lib/gsap'
import { useScene } from '../lib/useScene'
import { setUI } from '../lib/store'
import { scrollToTarget } from '../lib/scroll'
import { useOrientation, seeded } from '../lib/media'
import { rippleWipe } from '../lib/transitions'
import { LINKS } from '../config'
import KineticText from '../components/landing/KineticText'
import Button from '../components/landing/Button'
import SceneBg from '../components/landing/SceneBg'
import { AirParticles } from '../components/landing/Atmosphere'
import { AIR_PATHS } from '../components/landing/HawaMark'

/*
 * SCENE 09 — Final reveal. Every route from the story flows in from the edges of the screen
 * and resolves into the Hawa Mode mark, then the invitation appears.
 */
const LAY = {
  landscape: { w: 1600, h: 900, c: [800, 250], n: 14 },
  portrait: { w: 900, h: 1600, c: [450, 380], n: 10 },
}
const COLORS = ['var(--gold)', 'var(--sage)', 'var(--cream)', 'var(--terracotta)']

export default function FinalCTASection() {
  const root = useRef(null)
  const o = useOrientation()
  const L = LAY[o]
  const [cx, cy] = L.c

  const streams = useMemo(() => {
    const r = seeded(o === 'portrait' ? 3 : 23)
    return Array.from({ length: L.n }).map((_, i) => {
      const a = (i / L.n) * Math.PI * 2 + r() * 0.3
      const far = Math.max(L.w, L.h) * 0.75
      const sx = cx + Math.cos(a) * far
      const sy = cy + Math.sin(a) * far * 0.7
      const bend = (r() - 0.5) * 420
      const mx = (sx + cx) / 2 - Math.sin(a) * bend
      const my = (sy + cy) / 2 + Math.cos(a) * bend
      const ex = cx + Math.cos(a) * 92
      const ey = cy + Math.sin(a) * 92
      return { d: `M${sx.toFixed(0)} ${sy.toFixed(0)} Q${mx.toFixed(0)} ${my.toFixed(0)} ${ex.toFixed(0)} ${ey.toFixed(0)}`, color: COLORS[i % COLORS.length] }
    })
  }, [o, L.n, L.w, L.h, cx, cy])

  useScene(
    root,
    ({ q, mobile }) => {
      rippleWipe(root.current)
      const loops = [gsap.to(q('.fc-halo'), { attr: { r: 170 }, opacity: 0, duration: 3, repeat: -1, stagger: 1.5, ease: 'power2.out', paused: true })]
      const tl = gsap.timeline({
        defaults: { ease: 'none' },
        scrollTrigger: {
          id: 'begin',
          trigger: root.current,
          start: 'top top',
          end: mobile ? '+=160%' : '+=170%',
          scrub: 0.9,
          pin: true,
          anticipatePin: 1,
          onUpdate: (s) => s.isActive && setUI({ scene: 9, theme: 'dark' }),
          onToggle: (s) => loops.forEach((l) => (s.isActive ? l.play() : l.pause())),
        },
      })
      tl.fromTo(q('.fc-stream'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 1.4, stagger: 0.05, ease: 'power2.inOut' }, 0)
        .fromTo(q('.fc-disc'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.8, ease: 'back.out(1.6)' }, 1.3)
        .fromTo(q('.fc-air'), { drawSVG: '0% 0%' }, { drawSVG: '0% 100%', duration: 0.7, stagger: 0.12 }, 1.6)
        .fromTo(q('.fc-goal'), { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.4, ease: 'back.out(3)' }, 2.1)
        .to(q('.fc-stream'), { opacity: 0.35, duration: 0.6 }, 2.0)
        .fromTo(q('.fc-title .wi'), { yPercent: 115, rotate: 4 }, { yPercent: 0, rotate: 0, duration: 0.9, stagger: 0.05, ease: 'power3.out' }, 1.9)
        .fromTo(q('.fc-fade'), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.6, stagger: 0.1 }, 2.4)
        .to({}, { duration: 0.8 })
    },
    [o]
  )

  return (
    <section ref={root} id="start" className="scene final" data-theme="dark" data-scene="9">
      <SceneBg className="final__bg">
        <AirParticles tone="dark" className="final__air" />
      </SceneBg>

      <svg className="final__svg" viewBox={`0 0 ${L.w} ${L.h}`} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        {streams.map((s, i) => (
          <g key={i}>
            <path className="fc-stream" d={s.d} stroke={s.color} />
          </g>
        ))}
        <circle className="fc-halo" cx={cx} cy={cy} r="100" />
        <circle className="fc-halo" cx={cx} cy={cy} r="100" />
        <g transform={`translate(${cx} ${cy}) scale(4.2)`}>
          <circle className="fc-disc" r="22.5" fill="var(--cream)" />
          <g fill="none" stroke="var(--olive-deep)" strokeWidth="3.2" strokeLinecap="round">
            {AIR_PATHS.map((d) => (
              <path key={d} className="fc-air" d={d} />
            ))}
          </g>
          <circle className="fc-goal" cx="13" cy="2" r="3.4" fill="var(--gold)" />
        </g>
      </svg>

      <div className="final__copy">
        <KineticText
          as="h2"
          className="fc-title"
          parts={[{ t: 'Your city. Your journey.' }, { br: true }, { t: 'A better choice.', em: true }]}
        />
        <p className="fc-fade final__sub">Make your next commute a more informed one.</p>
        <div className="final__ctas fc-fade">
          <Button variant="gold" href={LINKS.app}>
            Plan your journey
          </Button>
          <Button variant="ghost-light" onClick={() => scrollToTarget('how')}>
            See how it works again
          </Button>
        </div>
      </div>
    </section>
  )
}
