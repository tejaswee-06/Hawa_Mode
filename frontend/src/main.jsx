import { StrictMode, Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import '@fontsource/manrope/latin-400.css'
import '@fontsource/manrope/latin-500.css'
import '@fontsource/manrope/latin-600.css'
import '@fontsource/manrope/latin-700.css'
import '@fontsource/manrope/latin-800.css'
import '@fontsource/instrument-serif/latin-400.css'
import '@fontsource/instrument-serif/latin-400-italic.css'
import './styles/tokens.css'
import './styles/global.css'
import './styles/landing.css'
import './components/landing/PixelSnow.css'
import './components/landing/SwarmCursor.css'
import './styles/chrome.css'
import './lib/settings' // applies saved accessibility settings to <html> before first paint
import LandingPage from './pages/LandingPage'
import Dock from './components/global/Dock'
import GlobalEffects from './components/global/GlobalEffects'

if ('scrollRestoration' in history) history.scrollRestoration = 'manual'

// The application is split from the landing page so the cinematic page stays light.
const AppRoot = lazy(() => import('./components/app/AppRoot'))

function Loading() {
  return (
    <div className="boot" role="status" aria-live="polite">
      <span className="boot__dot" />
      Loading Hawa Mode…
    </div>
  )
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <GlobalEffects />
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route
          path="/app/*"
          element={
            <Suspense fallback={<Loading />}>
              <AppRoot />
            </Suspense>
          }
        />
        <Route
          path="*"
          element={
            <Suspense fallback={<Loading />}>
              <AppRoot notFound />
            </Suspense>
          }
        />
      </Routes>
      <Dock />
    </BrowserRouter>
  </StrictMode>
)
