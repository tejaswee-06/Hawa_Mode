import { lazy, Suspense } from 'react'
import { useLocation } from 'react-router-dom'
import SwarmCursor from '../landing/SwarmCursor'
import { hasWebGL2, useFinePointer, useMediaQuery, useReducedMotion } from '../../lib/media'
import { useSettings } from '../../lib/settings'

const PixelSnow = lazy(() => import('../landing/PixelSnow'))

/**
 * Site-wide ambient layer: React Bits PixelSnow (airborne particles) + SwarmCursor.
 *
 * One reusable instance for every application page. The landing page already art-directs both
 * effects scene by scene (hero swarm, per-section particles), so this layer steps aside there.
 *
 * - Sits BEHIND all content (z-index 0, pointer-events: none): it never blocks a click, a map
 *   gesture, a form field or the dock, and never captures scrolling or touch.
 * - Off when: Settings → Visual effects is off, reduced motion is on (system or Settings),
 *   WebGL2 is missing, or the page is hidden (both components pause their own loops).
 * - The cursor swarm only runs with a fine pointer (mouse/trackpad); touch screens get particles only,
 *   at a lower density and DPR.
 */
export default function GlobalEffects() {
  const { pathname } = useLocation()
  const settings = useSettings()
  const reduced = useReducedMotion()
  const fine = useFinePointer()
  const small = useMediaQuery('(max-width: 767px)')
  const contrast = settings.highContrast

  if (pathname === '/' || !settings.effects || reduced || typeof window === 'undefined' || !hasWebGL2()) return null

  return (
    <div className="gfx" aria-hidden="true">
      <div className="gfx__snow">
        <Suspense fallback={null}>
          <PixelSnow
            color={contrast ? '#1f251b' : '#5f6f4a'}
            variant="round"
            density={small ? 0.12 : 0.22}
            speed={0.45}
            wind={0.28}
            sway={0.55}
            flakeSize={0.5}
            pixelSize={2}
            depth={0.7}
            glow={0.4}
            twinkle={0.2}
            opacity={contrast ? 0.35 : 0.6}
            fade={0.2}
            lightMode
            mouseInteraction={fine && !small}
            intro={false}
            dpr={small ? 1 : 1.25}
          />
        </Suspense>
      </div>
      {fine && !small && (
        <SwarmCursor
          className="gfx__swarm"
          count={420}
          size={2.3}
          spread={80}
          swirl={0.55}
          tail={0.5}
          trail={0.5}
          depth={0.55}
          color={contrast ? '#1f251b' : '#566943'}
          accentColor="#C5A66A"
          lightMode
          idle="hide"
          clickEffect="pulse"
          targets=""
          intro={false}
          dpr={1.25}
        />
      )}
    </div>
  )
}
