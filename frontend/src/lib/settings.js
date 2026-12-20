/**
 * Accessibility + experience settings, shared by the whole website (landing page and app),
 * the global visual effects and the voice assistant's tools.
 *
 * An external store (not a React context) so non-React code — media hooks, GSAP scenes,
 * voice client tools — can read and change it. Saved in localStorage on this device only.
 */
import { useSyncExternalStore } from 'react'

const KEY = 'hawa.settings.v1'

export const DEFAULT_SETTINGS = {
  highContrast: false,
  reducedMotion: 'system', // 'system' | 'reduce' | 'allow'
  textScale: 1, // 1 | 1.15 | 1.3
  effects: true, // PixelSnow + SwarmCursor
  voiceShortcut: true, // Alt+V starts / stops the assistant
  handsFree: false, // large "drive" view while the assistant is live
  language: 'en', // advisory text language: 'en' | 'hinglish'
  underlineLinks: false,
}

export const SETTING_LIMITS = {
  reducedMotion: ['system', 'reduce', 'allow'],
  textScale: [1, 1.15, 1.3],
  language: ['en', 'hinglish'],
}

function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || 'null')
    return raw && typeof raw === 'object' ? { ...DEFAULT_SETTINGS, ...raw } : { ...DEFAULT_SETTINGS }
  } catch {
    return { ...DEFAULT_SETTINGS }
  }
}

let state = typeof window === 'undefined' ? { ...DEFAULT_SETTINGS } : load()
const listeners = new Set()

const systemReduce = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** True when animation should be minimised (system preference or the user's override). */
export function motionReduced(s = state) {
  if (s.reducedMotion === 'reduce') return true
  if (s.reducedMotion === 'allow') return false
  return systemReduce()
}

export function applyToDocument(s = state) {
  if (typeof document === 'undefined') return
  const html = document.documentElement
  html.dataset.contrast = s.highContrast ? 'high' : 'normal'
  html.dataset.motion = motionReduced(s) ? 'reduce' : 'full'
  html.dataset.links = s.underlineLinks ? 'underline' : 'normal'
  html.style.setProperty('--text-scale', String(s.textScale))
}

export const getSettings = () => state

/** Validated partial update. Returns the new settings. */
export function setSettings(patch) {
  const next = { ...state }
  for (const [k, v] of Object.entries(patch || {})) {
    if (!(k in DEFAULT_SETTINGS)) continue
    if (SETTING_LIMITS[k] && !SETTING_LIMITS[k].includes(v)) continue
    if (typeof DEFAULT_SETTINGS[k] === 'boolean') next[k] = Boolean(v)
    else next[k] = v
  }
  state = next
  try {
    localStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    /* private mode: settings still apply for this visit */
  }
  applyToDocument(state)
  listeners.forEach((l) => l())
  return state
}

export function resetSettings() {
  return setSettings(DEFAULT_SETTINGS)
}

const subscribe = (l) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export const useSettings = () => useSyncExternalStore(subscribe, getSettings, getSettings)

// Re-apply when the OS-level reduced-motion preference changes.
if (typeof window !== 'undefined') {
  applyToDocument(state)
  window.matchMedia?.('(prefers-reduced-motion: reduce)').addEventListener?.('change', () => {
    applyToDocument(state)
    listeners.forEach((l) => l())
  })
}
