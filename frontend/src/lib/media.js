import { useEffect, useState } from 'react'
import { motionReduced, useSettings } from './settings'

const PORTRAIT = '(max-width: 767px), (max-width: 1100px) and (max-aspect-ratio: 4/5)'

export function useMediaQuery(query) {
  const get = () => typeof window !== 'undefined' && window.matchMedia(query).matches
  const [match, setMatch] = useState(get)
  useEffect(() => {
    const mq = window.matchMedia(query)
    const on = () => setMatch(mq.matches)
    on()
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [query])
  return match
}

/** 'portrait' for phones / tall screens, 'landscape' otherwise. Used to swap SVG compositions. */
export const useOrientation = () => (useMediaQuery(PORTRAIT) ? 'portrait' : 'landscape')
/** System preference OR the user's override on the Settings page (Settings → Reduce motion). */
export const useReducedMotion = () => {
  const system = useMediaQuery('(prefers-reduced-motion: reduce)')
  const s = useSettings()
  return s.reducedMotion === 'reduce' ? true : s.reducedMotion === 'allow' ? false : system || motionReduced(s)
}
export const useFinePointer = () => useMediaQuery('(hover: hover) and (pointer: fine)')

let webgl2
/** Both React Bits effects need WebGL2. Checked once, then cached. */
export function hasWebGL2() {
  if (webgl2 !== undefined) return webgl2
  try {
    const c = document.createElement('canvas')
    const gl = c.getContext('webgl2')
    webgl2 = !!gl
    gl?.getExtension('WEBGL_lose_context')?.loseContext()
  } catch {
    webgl2 = false
  }
  return webgl2
}

/** Deterministic pseudo-random so compositions are art-directed, not different on every load. */
export function seeded(seed = 7) {
  let s = seed
  return () => {
    s = (s * 16807) % 2147483647
    return (s - 1) / 2147483646
  }
}
