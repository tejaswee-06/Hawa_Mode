/**
 * Tiny bridge between the global bottom dock (rendered on every page, including the landing page)
 * and the Hawa Assistant, which lives inside the application shell.
 *
 * - requestVoice('toggle' | 'start' | 'stop' | 'open'): ask the assistant to act.
 * - publishVoiceState / useVoiceState: the dock shows whether the assistant is live.
 */
import { useSyncExternalStore } from 'react'

const EVENT = 'hawa:voice'
let state = { phase: 'idle', live: false, mounted: false }
const listeners = new Set()

export function requestVoice(action = 'toggle') {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { action } }))
}

export function onVoiceRequest(fn) {
  const h = (e) => fn(e.detail?.action || 'toggle')
  window.addEventListener(EVENT, h)
  return () => window.removeEventListener(EVENT, h)
}

export function publishVoiceState(patch) {
  const next = { ...state, ...patch }
  if (next.phase === state.phase && next.live === state.live && next.mounted === state.mounted) return
  state = next
  listeners.forEach((l) => l())
}

const subscribe = (l) => {
  listeners.add(l)
  return () => listeners.delete(l)
}
export const getVoiceState = () => state
export const useVoiceState = () => useSyncExternalStore(subscribe, getVoiceState, getVoiceState)
