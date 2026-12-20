import { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { Link, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import '../../styles/app.css'
import { JourneyProvider, useHawa } from '../../lib/journey'
import { ToastProvider } from '../../lib/toast'
import { onReplayTour, replayTour, shouldShowTour } from '../../lib/onboarding'
import { HawaLogo } from '../landing/HawaMark'
import { Loading } from './ui'
import PlannerPage from '../../pages/PlannerPage'
import DeparturePage from '../../pages/DeparturePage'
import InsightsPage from '../../pages/InsightsPage'
import AboutPage from '../../pages/AboutPage'
import ContactPage from '../../pages/ContactPage'
import HelpPage from '../../pages/HelpPage'
import SettingsPage from '../../pages/SettingsPage'
import NotFoundPage from '../../pages/NotFoundPage'
import Tour from '../onboarding/Tour'
import VoiceAssistant from '../voice/VoiceAssistant'

// Leaflet only loads when the route results are opened.
const RoutesPage = lazy(() => import('../../pages/RoutesPage'))

function StatusPill() {
  const { health } = useHawa()
  const mode = health.data?.data_mode
  const label =
    health.state === 'checking' ? 'Connecting…' : health.state === 'offline' ? 'Server offline' : mode === 'fixture' ? 'Online · demo data' : 'Online · live data'
  const tone = health.state === 'offline' ? 'off' : mode === 'fixture' ? 'demo' : health.state === 'online' ? 'on' : 'wait'
  return (
    <span className={`status-pill status-pill--${tone}`} role="status" title={health.data?.graph_error || label}>
      <i aria-hidden="true" />
      {label}
    </span>
  )
}

function Menu() {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const { saved } = useHawa()
  useEffect(() => {
    if (!open) return undefined
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false)
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  return (
    <div className="amenu" ref={ref}>
      <button type="button" className="amenu__btn" aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen((o) => !o)}>
        <span className="amenu__icon" aria-hidden="true">
          <span />
          <span />
          <span />
        </span>
        <span className="amenu__label">Menu</span>
      </button>
      {open && (
        <div className="amenu__pop" role="menu">
          <p className="amenu__note">No account needed. Saved journeys stay in this browser.</p>
          <Link role="menuitem" to="/app#saved" onClick={() => setOpen(false)}>
            Saved journeys <b>{saved.length}</b>
          </Link>
          <button
            role="menuitem"
            type="button"
            onClick={() => {
              setOpen(false)
              replayTour()
            }}
          >
            Take the tour again
          </button>
          <Link role="menuitem" to="/app/contact" onClick={() => setOpen(false)}>
            Contact &amp; feedback
          </Link>
          <Link role="menuitem" to="/app/settings" onClick={() => setOpen(false)}>
            Settings &amp; accessibility
          </Link>
          <a role="menuitem" href="/">
            Back to the Hawa Mode homepage
          </a>
        </div>
      )}
    </div>
  )
}

/** Slim brand bar. Navigation lives in the fixed bottom dock (components/global/Dock.jsx). */
function Header() {
  return (
    <header className="ahead">
      <a href="/" className="ahead__logo" aria-label="Hawa Mode homepage">
        <HawaLogo size={32} />
        <span className="wordmark__text">
          HAWA <span>MODE</span>
        </span>
      </a>
      <span className="ahead__spacer" />
      <div className="ahead__right">
        <StatusPill />
        <Menu />
      </div>
    </header>
  )
}

function FixtureBanner() {
  const { health } = useHawa()
  if (health.data?.data_mode !== 'fixture') return null
  return (
    <div className="banner banner--fixture" role="note">
      <strong>Demo mode.</strong> The server is running with a synthetic road graph and synthetic PM2.5 values (fixture data). Results show how Hawa
      Mode works; they are not real Mumbai roads or air-quality data.
    </div>
  )
}

function Shell({ notFound }) {
  const hawa = useHawa()
  const location = useLocation()
  const navigate = useNavigate()
  const [tour, setTour] = useState(false)

  useEffect(() => {
    if (shouldShowTour()) {
      const t = setTimeout(() => setTour(true), 700)
      return () => clearTimeout(t)
    }
    return undefined
  }, [])
  useEffect(() => onReplayTour(() => setTour(true)), [])
  useEffect(() => {
    window.scrollTo(0, 0)
    document.body.style.overflow = ''
  }, [location.pathname])
  useEffect(() => {
    if (!location.hash) return undefined
    const t = setTimeout(() => document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 450)
    return () => clearTimeout(t)
  }, [location.hash, location.pathname])
  useEffect(() => {
    const titles = {
      '/app': 'Planner',
      '/app/routes': 'Route comparison',
      '/app/departure': 'Departure planner',
      '/app/insights': 'City insights',
      '/app/about': 'About',
      '/app/contact': 'Contact',
      '/app/help': 'Help',
      '/app/settings': 'Settings & accessibility',
    }
    document.title = `${titles[location.pathname.replace(/\/$/, '')] || 'Page not found'} · Hawa Mode`
  }, [location.pathname])

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Header />
      <FixtureBanner />
      <main id="main" className="amain" tabIndex={-1}>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
          >
            {notFound ? (
              <NotFoundPage />
            ) : (
              <Suspense fallback={<Loading>Loading the route map…</Loading>}>
                <Routes location={location}>
                  <Route index element={<PlannerPage />} />
                  <Route path="routes" element={<RoutesPage />} />
                  <Route path="departure" element={<DeparturePage />} />
                  <Route path="insights" element={<InsightsPage />} />
                  <Route path="about" element={<AboutPage />} />
                  <Route path="contact" element={<ContactPage />} />
                  <Route path="help" element={<HelpPage />} />
                  <Route path="settings" element={<SettingsPage />} />
                  <Route path="*" element={<NotFoundPage />} />
                </Routes>
              </Suspense>
            )}
          </motion.div>
        </AnimatePresence>
      </main>
      <footer className="afoot">
        <span>
          <HawaLogo size={22} /> Hawa Mode · pilot corridor Bandra West ↔ Goregaon West
        </span>
        <span>
          Estimates only — not a measurement, a dose or medical advice. Map data © OpenStreetMap contributors · Air quality: Open-Meteo / CAMS.
        </span>
        <nav aria-label="Footer">
          <a href="/">Home</a>
          <Link to="/app/about">About</Link>
          <Link to="/app/help">Help</Link>
          <Link to="/app/contact">Contact</Link>
          <Link to="/app/help#privacy">Privacy</Link>
        </nav>
      </footer>
      <VoiceAssistant navigate={navigate} openTour={() => setTour(true)} setMapOverlay={hawa.setMapOverlay} />
      {tour && <Tour onClose={() => setTour(false)} />}
    </div>
  )
}

export default function AppRoot({ notFound = false }) {
  return (
    <ToastProvider>
      <JourneyProvider>
        <Shell notFound={notFound} />
      </JourneyProvider>
    </ToastProvider>
  )
}
