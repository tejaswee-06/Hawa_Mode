import { useRef } from 'react'
import { Link } from 'react-router-dom'
import { gsap } from '../../lib/gsap'
import { useScene } from '../../lib/useScene'
import KineticText from '../landing/KineticText'

/** Page heading with the landing page's kinetic word reveal, toned down for the app. */
export function PageHead({ eyebrow, title, em, children, actions }) {
  const ref = useRef(null)
  useScene(ref, ({ q }) => {
    gsap
      .timeline({ defaults: { ease: 'expo.out' } })
      .fromTo(q('.wi'), { yPercent: 115 }, { yPercent: 0, duration: 0.9, stagger: 0.04 })
      .fromTo(q('.ph-fade'), { opacity: 0, y: 12 }, { opacity: 1, y: 0, duration: 0.6, stagger: 0.06 }, 0.15)
  })
  return (
    <header ref={ref} className="ph">
      <div>
        {eyebrow && (
          <p className="eyebrow ph-fade">
            <span className="eyebrow__dot" /> {eyebrow}
          </p>
        )}
        <KineticText as="h1" className="ph__title" parts={[{ t: title }, ...(em ? [{ t: em, em: true }] : [])]} />
        {children && <div className="ph__body ph-fade">{children}</div>}
      </div>
      {actions && <div className="ph__actions ph-fade">{actions}</div>}
    </header>
  )
}

/** Staggered entrance for a group of cards (skipped with reduced motion). */
export function Stagger({ as: Tag = 'div', className = '', children, selector = ':scope > *', ...rest }) {
  const ref = useRef(null)
  useScene(ref, () => {
    gsap.fromTo(ref.current.querySelectorAll(selector), { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.7, stagger: 0.07, ease: 'power3.out', clearProps: 'transform' })
  })
  return (
    <Tag ref={ref} className={className} {...rest}>
      {children}
    </Tag>
  )
}

export function Card({ className = '', title, chip, children, as: Tag = 'section', ...rest }) {
  return (
    <Tag className={`card ${className}`} {...rest}>
      {(title || chip) && (
        <header className="card__head">
          {title && <h2 className="card__title">{title}</h2>}
          {chip}
        </header>
      )}
      {children}
    </Tag>
  )
}

export const Chip = ({ tone = 'olive', children, title }) => (
  <span className={`chip chip--${tone}`} title={title}>
    {children}
  </span>
)

export function Stat({ label, value, sub, tone }) {
  return (
    <div className={`stat${tone ? ` stat--${tone}` : ''}`}>
      <span className="stat__label">{label}</span>
      <span className="stat__value">{value}</span>
      {sub && <span className="stat__sub">{sub}</span>}
    </div>
  )
}

export function Spinner({ label = 'Loading' }) {
  return (
    <span className="spinner" role="status" aria-label={label}>
      <span />
      <span />
      <span />
    </span>
  )
}

export function Loading({ children = 'Loading…' }) {
  return (
    <div className="state state--loading" role="status" aria-live="polite">
      <Spinner />
      <p>{children}</p>
    </div>
  )
}

export function ErrorPanel({ error, onRetry, title = 'Something went wrong' }) {
  if (!error) return null
  const offline = error.kind === 'offline' || error.kind === 'timeout'
  return (
    <div className={`state state--error${offline ? ' is-offline' : ''}`} role="alert">
      <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        {offline ? <path d="M2 8.8a15 15 0 0 1 20 0M5 12.6a10 10 0 0 1 14 0M8.5 16.4a5 5 0 0 1 7 0M12 20h.01M3 3l18 18" /> : <path d="M12 8v5M12 16.5h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" />}
      </svg>
      <div>
        <strong>{offline ? 'The Hawa Mode server is not reachable' : title}</strong>
        <p>{error.message}</p>
        {error.howToFix && <p className="state__fix">{error.howToFix}</p>}
      </div>
      {onRetry && (
        <button type="button" className="abtn abtn--ghost" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}

export function Empty({ title, children, to = '/app', cta = 'Plan a journey' }) {
  return (
    <div className="state state--empty">
      <svg viewBox="0 0 64 64" width="64" height="64" aria-hidden="true" fill="none" strokeLinecap="round">
        <circle cx="32" cy="32" r="29" stroke="var(--sage)" strokeWidth="2" strokeDasharray="3 6" />
        <path d="M16 40c8-12 16 4 24-8s8-8 8-8" stroke="var(--olive)" strokeWidth="3" />
        <circle cx="16" cy="40" r="4" fill="var(--olive-deep)" />
        <circle cx="48" cy="24" r="4" fill="var(--gold)" />
      </svg>
      <strong>{title}</strong>
      {children && <p>{children}</p>}
      {to && (
        <Link className="abtn abtn--solid" to={to}>
          {cta}
        </Link>
      )}
    </div>
  )
}

/** Data provenance label: never let a number travel without saying what it is. */
export function Provenance({ mode }) {
  if (mode === 'fixture')
    return (
      <Chip tone="terracotta" title="Synthetic demonstration data, not real Mumbai roads or observations">
        Fixture · synthetic
      </Chip>
    )
  if (mode === 'live')
    return (
      <Chip tone="olive" title="Live Open-Meteo/CAMS model data and the real OpenStreetMap graph">
        Live · model estimate
      </Chip>
    )
  return null
}
