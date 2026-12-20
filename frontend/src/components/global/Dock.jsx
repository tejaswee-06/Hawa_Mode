import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { ChartLine, CircleHelp, Clock, Compass, Ellipsis, House, Info, Loader2, Mail, Mic, Navigation, Route, Settings, Square } from 'lucide-react'
import { requestVoice, useVoiceState } from '../../lib/voiceBus'
import { scrollToTarget } from '../../lib/scroll'
import { useMediaQuery } from '../../lib/media'

const ITEMS = [
  { to: '/', label: 'Home', icon: House, end: true },
  { to: '/app', label: 'Planner', icon: Navigation, end: true, primary: true },
  { to: '/app/routes', label: 'Routes', icon: Route, primary: true },
  { to: '/app/departure', label: 'Departure', icon: Clock, primary: true },
  { to: '/app/insights', label: 'Insights', icon: ChartLine },
  { to: '/app/about', label: 'About', icon: Info },
  { to: '/app/help', label: 'Help', icon: CircleHelp },
  { to: '/app/settings', label: 'Settings & accessibility', short: 'Settings', icon: Settings },
]
const MORE_EXTRA = [{ to: '/app/contact', label: 'Contact & feedback', icon: Mail }]

const LANDING_SECTIONS = [
  { label: 'Top', to: 'top' },
  { label: 'How it works', to: 'how' },
  { label: 'Routes', to: 'routes' },
  { label: 'Insights', to: 'insights' },
  { label: 'Technology', to: 'technology' },
]

function usePopover() {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false)
    const esc = (e) => {
      if (e.key === 'Escape') {
        setOpen(false)
        ref.current?.querySelector('button')?.focus()
      }
    }
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  return { open, setOpen, ref }
}

function DockLink({ item, onNavigate }) {
  const Icon = item.icon
  return (
    <NavLink to={item.to} end={item.end} className={({ isActive }) => `dock__item${isActive ? ' is-active' : ''}`} aria-label={item.label} onClick={onNavigate}>
      <Icon className="dock__icon" aria-hidden="true" strokeWidth={1.9} />
      <span className="dock__label">{item.short || item.label}</span>
      <span className="dock__tip" aria-hidden="true">
        {item.label}
      </span>
    </NavLink>
  )
}

/**
 * Fixed bottom dock: the one navigation bar of the whole website (landing page and app).
 * Keyboard: Tab into it, then ← / → move between items. The mic starts / ends the voice assistant.
 */
export default function Dock() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const narrow = useMediaQuery('(max-width: 720px)')
  const voice = useVoiceState()
  const more = usePopover()
  const page = usePopover()
  const onLanding = pathname === '/'

  useEffect(() => {
    more.setOpen(false)
    page.setOpen(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname])

  const onKeyDown = (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const items = [...e.currentTarget.querySelectorAll('.dock__bar > .dock__item, .dock__bar > .dock__pop > .dock__item, .dock__bar > .dock__mic')]
    const i = items.indexOf(document.activeElement)
    if (i < 0) return
    e.preventDefault()
    items[(i + (e.key === 'ArrowRight' ? 1 : -1) + items.length) % items.length]?.focus()
  }

  const mic = () => {
    if (!voice.mounted) navigate('/app', { state: { voice: 'start' } })
    else requestVoice('toggle')
  }
  const busy = ['checking', 'permission', 'authorising', 'connecting'].includes(voice.phase)
  const MicIcon = voice.live ? Square : busy ? Loader2 : Mic
  const micLabel = voice.live ? 'End the voice conversation (Alt+V)' : busy ? 'Voice assistant is starting' : 'Talk to Hawa Assistant (Alt+V)'

  const visible = narrow ? ITEMS.filter((i) => i.primary) : ITEMS
  const hidden = narrow ? [...ITEMS.filter((i) => !i.primary), ...MORE_EXTRA] : MORE_EXTRA

  const micBtn = (
    <button type="button" className={`dock__mic${voice.live ? ' is-live' : ''}${busy ? ' is-busy' : ''}`} onClick={mic} aria-label={micLabel} aria-pressed={voice.live} data-tour="voice">
      <MicIcon className="dock__icon" aria-hidden="true" strokeWidth={2.1} />
      <span className="dock__tip" aria-hidden="true">
        {voice.live ? 'End conversation' : 'Hawa Assistant'}
      </span>
    </button>
  )

  return (
    <nav className="dock" aria-label="Main" onKeyDown={onKeyDown}>
      <div className="dock__bar">
        {narrow ? (
          <>
            {visible.slice(0, 2).map((i) => (
              <DockLink key={i.to} item={i} />
            ))}
            {micBtn}
            {visible.slice(2).map((i) => (
              <DockLink key={i.to} item={i} />
            ))}
          </>
        ) : (
          <>
            {visible.map((i) => (
              <DockLink key={i.to} item={i} />
            ))}
            <span className="dock__sep" aria-hidden="true" />
            {micBtn}
          </>
        )}

        {onLanding && !narrow && (
          <div className="dock__pop" ref={page.ref}>
            <button type="button" className="dock__item" aria-haspopup="menu" aria-expanded={page.open} aria-label="Sections on this page" onClick={() => page.setOpen((o) => !o)}>
              <Compass className="dock__icon" aria-hidden="true" strokeWidth={1.9} />
              <span className="dock__label">Sections</span>
            </button>
            {page.open && (
              <div className="dock__menu" role="menu">
                {LANDING_SECTIONS.map((s) => (
                  <button key={s.to} role="menuitem" type="button" onClick={() => (page.setOpen(false), scrollToTarget(s.to))}>
                    {s.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="dock__pop" ref={more.ref}>
          <button type="button" className="dock__item" aria-haspopup="menu" aria-expanded={more.open} aria-label="More pages" onClick={() => more.setOpen((o) => !o)}>
            <Ellipsis className="dock__icon" aria-hidden="true" strokeWidth={1.9} />
            <span className="dock__label">More</span>
          </button>
          {more.open && (
            <div className="dock__menu" role="menu">
              {hidden.map((i) => {
                const Icon = i.icon
                return (
                  <NavLink key={i.to} role="menuitem" to={i.to} end={i.end} onClick={() => more.setOpen(false)}>
                    <Icon size={16} aria-hidden="true" /> {i.label}
                  </NavLink>
                )
              })}
              {onLanding &&
                narrow &&
                LANDING_SECTIONS.map((s) => (
                  <button key={s.to} role="menuitem" type="button" onClick={() => (more.setOpen(false), scrollToTarget(s.to))}>
                    <Compass size={16} aria-hidden="true" /> {s.label}
                  </button>
                ))}
            </div>
          )}
        </div>
      </div>
    </nav>
  )
}
