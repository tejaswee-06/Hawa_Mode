import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { markTour } from '../../lib/onboarding'

/*
 * First-time walkthrough. Shown automatically on the first visit to /app (stored in
 * localStorage as "hawa.tour.v1"), replayable from Help or the menu. Works offline: it never
 * calls the backend.
 */
const Art = ({ k }) => {
  const s = { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' }
  const arts = {
    welcome: (
      <g {...s}>
        <circle cx="60" cy="60" r="46" stroke="var(--sage)" strokeWidth="2" strokeDasharray="2 8" className="tour-spin" />
        <path d="M30 54c10-8 20 6 30-2s14-6 18-4" stroke="var(--olive-deep)" strokeWidth="5" />
        <path d="M30 68c10-8 20 6 30-2" stroke="var(--olive)" strokeWidth="5" />
        <circle cx="84" cy="62" r="6" fill="var(--gold)" />
      </g>
    ),
    plan: (
      <g {...s}>
        <rect x="22" y="26" width="76" height="22" rx="11" fill="var(--cream)" stroke="var(--olive-deep)" strokeWidth="2" />
        <rect x="22" y="56" width="76" height="22" rx="11" fill="var(--cream)" stroke="var(--olive-deep)" strokeWidth="2" />
        <circle cx="34" cy="37" r="4" fill="var(--olive)" />
        <circle cx="34" cy="67" r="4" fill="var(--gold)" />
        <rect x="22" y="86" width="76" height="14" rx="7" fill="var(--olive-deep)" />
      </g>
    ),
    compare: (
      <g {...s}>
        <path d="M24 92 C40 70 70 70 96 28" stroke="var(--terracotta)" strokeWidth="5" className="tour-draw" />
        <path d="M24 92 C30 50 60 40 96 28" stroke="var(--olive-deep)" strokeWidth="5" className="tour-draw tour-draw--2" />
        <circle cx="24" cy="92" r="7" fill="var(--cream)" stroke="var(--olive-deep)" strokeWidth="3" />
        <circle cx="96" cy="28" r="7" fill="var(--gold)" />
      </g>
    ),
    exposure: (
      <g {...s}>
        {[[40, 44, 6], [62, 36, 4], [78, 52, 7], [52, 62, 5], [70, 72, 4], [44, 80, 3]].map(([x, y, r], i) => (
          <circle key={i} cx={x} cy={y} r={r} fill="var(--terracotta)" opacity={0.35 + i * 0.1} className="tour-float" style={{ animationDelay: `${i * 0.2}s` }} />
        ))}
        <path d="M20 100h80" stroke="var(--olive-deep)" strokeWidth="3" />
      </g>
    ),
    when: (
      <g {...s}>
        {[64, 56, 48, 40, 32, 44].map((h, i) => (
          <rect key={i} x={18 + i * 15} y={100 - h} width="10" height={h} rx="4" fill={i === 4 ? 'var(--olive-deep)' : i < 2 ? 'var(--terracotta)' : 'var(--sage)'} />
        ))}
      </g>
    ),
    insights: (
      <g {...s}>
        <path d="M20 86 L40 70 L56 76 L72 52 L100 40" stroke="var(--olive)" strokeWidth="4" className="tour-draw" />
        <circle cx="100" cy="40" r="5" fill="var(--gold)" />
        <path d="M20 100h80M20 30v70" stroke="var(--olive-deep)" strokeWidth="2" opacity=".5" />
      </g>
    ),
    voice: (
      <g {...s}>
        <circle cx="60" cy="60" r="30" fill="var(--olive-deep)" />
        <circle cx="60" cy="60" r="40" stroke="var(--gold)" strokeWidth="2" className="tour-pulse" />
        <rect x="53" y="44" width="14" height="24" rx="7" fill="var(--cream)" />
        <path d="M46 62a14 14 0 0 0 28 0M60 76v6" stroke="var(--cream)" strokeWidth="3" />
      </g>
    ),
    done: (
      <g {...s}>
        <circle cx="60" cy="60" r="40" fill="var(--olive-deep)" />
        <path d="M42 61l12 12 24-26" stroke="var(--cream)" strokeWidth="6" className="tour-draw" />
      </g>
    ),
  }
  return (
    <svg viewBox="0 0 120 120" width="120" height="120" aria-hidden="true">
      {arts[k]}
    </svg>
  )
}

const STEPS = [
  { k: 'welcome', title: 'Welcome to Hawa Mode', lead: 'Your commute can be about more than getting there faster.', body: 'Hawa Mode is pollution-aware route planning: it compares how long a trip takes with how much fine-particle pollution (PM2.5) you are likely to pass through.' },
  { k: 'plan', title: 'Plan your journey', lead: 'Four things: origin, destination, date and time.', body: 'Pick places in the pilot corridor (Bandra West ↔ Goregaon West) or enter exact coordinates, then choose when you want to leave, in Mumbai time.' },
  { k: 'compare', title: 'Compare routes', lead: 'Fastest vs lowest estimated exposure.', body: 'You see both routes on a real map with their travel time, distance and route geometry. Sometimes both objectives choose the same road.' },
  { k: 'exposure', title: 'Understand exposure', lead: 'An estimated, comparative index in µg·h/m³.', body: 'It adds up modelled PM2.5 × time spent on each road. It helps you compare options. It is not an inhaled dose or a medical risk assessment, and the air model is coarse (~45 km).' },
  { k: 'when', title: 'Choose when to leave', lead: 'Six departure times, side by side.', body: 'The departure planner scores the next six hourly windows for your trip and highlights the lowest modelled exposure — only when the difference is meaningful.' },
  { k: 'insights', title: 'Explore city insights', lead: 'How fresh is the data?', body: 'City insights shows the environmental status: when data was last retrieved, the forecast horizon, model resolution and any missing or stale records.' },
  { k: 'voice', title: 'Meet your voice assistant', lead: 'Ask Hawa Assistant out loud.', body: 'Press the gold microphone in the bottom dock (or Alt+V) and just say where you are going — for example “Bandra to Goregaon at 6 pm”. It plans the routes, opens the map, checks departure times and explains the result, using only the numbers the server computed. Every page is also in the dock below.' },
  { k: 'done', title: "You're ready to make a more informed journey.", lead: '', body: 'You can replay this tour any time from Help or the menu.' },
]

export default function Tour({ onClose }) {
  const [i, setI] = useState(0)
  const [dir, setDir] = useState(1)
  const reduce = useReducedMotion()
  const box = useRef(null)
  const last = i === STEPS.length - 1
  const step = STEPS[i]

  const close = useCallback(
    (state) => {
      markTour(state)
      onClose()
    },
    [onClose]
  )
  const go = useCallback((d) => {
    setDir(d)
    setI((v) => Math.min(STEPS.length - 1, Math.max(0, v + d)))
  }, [])

  useEffect(() => {
    const prev = document.activeElement
    box.current?.focus()
    const key = (e) => {
      if (e.key === 'Escape') close('skipped')
      else if (e.key === 'ArrowRight' && !last) go(1)
      else if (e.key === 'ArrowLeft') go(-1)
      else if (e.key === 'Tab') {
        const f = box.current?.querySelectorAll('button')
        if (!f?.length) return
        const first = f[0]
        const end = f[f.length - 1]
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          end.focus()
        } else if (!e.shiftKey && document.activeElement === end) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    document.addEventListener('keydown', key)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', key)
      document.body.style.overflow = ''
      prev?.focus?.()
    }
  }, [close, go, last])

  return (
    <div className="tour" role="presentation">
      <motion.div className="tour__scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={() => close('skipped')} />
      <motion.div
        ref={box}
        className="tour__box"
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-title"
        aria-describedby="tour-body"
        tabIndex={-1}
        initial={reduce ? false : { opacity: 0, y: 30, scale: 0.97 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
      >
        <div className="tour__progress" role="img" aria-label={`Step ${i + 1} of ${STEPS.length}`}>
          {STEPS.map((s, n) => (
            <span key={s.k} className={n <= i ? 'is-on' : ''} />
          ))}
        </div>
        <AnimatePresence mode="wait" custom={dir} initial={false}>
          <motion.div
            key={step.k}
            className="tour__step"
            initial={reduce ? false : { opacity: 0, x: 30 * dir }}
            animate={{ opacity: 1, x: 0 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, x: -30 * dir }}
            transition={{ duration: 0.3 }}
          >
            <div className="tour__art">
              <Art k={step.k} />
            </div>
            <p className="tour__count">
              {last ? 'All set' : `Step ${i + 1} of ${STEPS.length - 1}`}
            </p>
            <h2 id="tour-title" className="tour__title">
              {step.title}
            </h2>
            {step.lead && <p className="tour__lead">{step.lead}</p>}
            <p id="tour-body" className="tour__body">
              {step.body}
            </p>
          </motion.div>
        </AnimatePresence>
        <div className="tour__nav">
          {!last ? (
            <button type="button" className="abtn abtn--quiet" onClick={() => close('skipped')}>
              Skip tour
            </button>
          ) : (
            <span />
          )}
          <div>
            {i > 0 && (
              <button type="button" className="abtn abtn--ghost" onClick={() => go(-1)}>
                Back
              </button>
            )}
            {last ? (
              <button type="button" className="abtn abtn--solid" onClick={() => close('done')}>
                Start exploring Hawa Mode
              </button>
            ) : (
              <button type="button" className="abtn abtn--solid" onClick={() => go(1)}>
                {i === STEPS.length - 2 ? 'Finish' : 'Next'}
              </button>
            )}
          </div>
        </div>
      </motion.div>
    </div>
  )
}
