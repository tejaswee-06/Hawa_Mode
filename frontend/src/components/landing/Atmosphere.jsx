import { lazy, Suspense } from 'react'
import SwarmCursor from './SwarmCursor'
import { hasWebGL2, useFinePointer, useMediaQuery, useReducedMotion } from '../../lib/media'

// PixelSnow has no children, so it can load lazily without remounting anything around it.
const PixelSnow = lazy(() => import('./PixelSnow'))

/** Static particle field shown when WebGL2 is missing (or before PixelSnow has loaded). */
function ParticleFallback({ tone = 'light' }) {
  return <div className={`particle-fallback particle-fallback--${tone}`} aria-hidden="true" />
}

/**
 * Environmental particles (React Bits PixelSnow), tuned for the warm palette.
 * - light: olive-sage pixels on cream/beige (lightMode draws coloured pixels, not glowing white)
 * - dark: soft cream motes on deep olive
 * Round pixels read as airborne particulate, not Christmas snowflakes.
 */
export function AirParticles({ tone = 'light', className = '' }) {
  const small = useMediaQuery('(max-width: 767px)')
  const reduced = useReducedMotion()
  if (typeof window === 'undefined' || !hasWebGL2()) return <ParticleFallback tone={tone} />

  const light = tone === 'light'
  return (
    <div className={`air-particles ${className}`} aria-hidden="true">
      <Suspense fallback={<ParticleFallback tone={tone} />}>
        <PixelSnow
          color={light ? '#5f6f4a' : '#e9dcc0'}
          variant="round"
          density={small ? 0.16 : light ? 0.32 : 0.22}
          speed={0.55}
          wind={0.3}
          sway={0.6}
          flakeSize={0.55}
          pixelSize={2}
          depth={0.7}
          glow={light ? 0.45 : 0.6}
          twinkle={0.25}
          brightness={light ? 1 : 0.85}
          opacity={light ? 0.72 : 0.55}
          fade={0.25}
          lightMode={light}
          mouseInteraction={!small}
          paused={reduced}
          dpr={small ? 1 : 1.5}
        />
      </Suspense>
    </div>
  )
}

/**
 * React Bits SwarmCursor, scoped to the hero only.
 * It is the page's only custom cursor effect, and the native cursor stays visible (hideCursor off)
 * so links and buttons always look clickable. Touch screens, reduced motion and devices without
 * WebGL2 get the plain content.
 */
export function HeroSwarm({ children }) {
  const fine = useFinePointer()
  const reduced = useReducedMotion()
  const wide = useMediaQuery('(min-width: 1101px)')
  const on = fine && !reduced && typeof window !== 'undefined' && hasWebGL2()

  return (
    <SwarmCursor
      className="hero__swarm"
      enabled={on}
      count={wide ? 800 : 480}
      size={2.6}
      spread={90}
      swirl={0.6}
      clickEffect="burst"
      color="#566943"
      accentColor="#C5A66A"
      lightMode
      depth={0.6}
      trail={0.5}
      idle="roam"
      dpr={1.5}
    >
      {children}
    </SwarmCursor>
  )
}
