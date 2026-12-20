import { read, write } from './storage'

const KEY = 'hawa.tour.v1'
const listeners = new Set()

/** 'done' | 'skipped' | null */
export const tourState = () => read(KEY, null)
export const markTour = (state) => write(KEY, state)
export const shouldShowTour = () => !tourState()

/** Ask the app shell to open the tour (from Help, the menu or the voice assistant). */
export function replayTour() {
  listeners.forEach((l) => l())
}
export function onReplayTour(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}
