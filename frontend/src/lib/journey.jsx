/**
 * Shared application state: server health, supported locations, the current journey,
 * the latest /route/compare result and saved journeys.
 *
 * The result always comes from the backend. If a request fails, the previous result is
 * cleared so stale numbers are never shown as if they belonged to the new journey.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { api, compareBody, istNow } from './api'
import { read, write } from './storage'
import { getSettings } from './settings'

const Ctx = createContext(null)

const defaultJourney = () => {
  const { date, time } = istNow(1)
  return {
    origin: { kind: 'named', name: 'Bandra West' },
    destination: { kind: 'named', name: 'Goregaon West' },
    date,
    time: `${time.slice(0, 2)}:00`,
  }
}

export function JourneyProvider({ children }) {
  // ---------------------------------------------------------------- server health
  const [health, setHealth] = useState({ state: 'checking', data: null })
  const checkHealth = useCallback(async () => {
    try {
      const data = await api.health()
      setHealth({ state: 'online', data })
      return true
    } catch {
      setHealth({ state: 'offline', data: null })
      return false
    }
  }, [])
  useEffect(() => {
    checkHealth()
    const t = setInterval(checkHealth, 30000)
    return () => clearInterval(t)
  }, [checkHealth])

  // ---------------------------------------------------------------- locations + corridor bbox
  const [meta, setMeta] = useState({ locations: [], bbox: null, graph: null, error: null, loaded: false })
  const loadMeta = useCallback(async () => {
    try {
      const [loc, graph] = await Promise.all([api.locations(), api.graphStatus().catch(() => null)])
      setMeta({ locations: loc.locations || [], note: loc.note, bbox: graph?.bbox || null, graph, error: null, loaded: true })
    } catch (error) {
      setMeta((m) => ({ ...m, error, loaded: true }))
    }
  }, [])
  useEffect(() => {
    if (health.state === 'online' && (!meta.loaded || meta.error)) loadMeta()
  }, [health.state, meta.loaded, meta.error, loadMeta])

  // ---------------------------------------------------------------- journey + result
  const [journey, setJourney] = useState(() => read('hawa.journey', null, 'session') || defaultJourney())
  const [run, setRunState] = useState({ status: 'idle', result: null, error: null, ranAt: null, journey: null })
  const runRef = useRef(run)
  const setRun = useCallback((r) => {
    runRef.current = r
    setRunState(r)
  }, [])
  const inflight = useRef(null) // { ctrl, key, promise }
  const [selectedRoute, setSelectedRoute] = useState('cleanest')
  const [mapOverlay, setMapOverlay] = useState(false) // colour the selected route by modelled PM2.5

  /**
   * Run /route/compare for a journey. Identical requests are de-duplicated: an identical
   * request already in flight is awaited, and an identical result younger than 5 minutes is
   * reused unless { force: true }. Used by the planner form AND the voice assistant, so both
   * always show the same, real backend result.
   */
  const compare = useCallback(async (j, { force = false } = {}) => {
    const body = { ...compareBody(j), language: getSettings().language }
    const key = JSON.stringify(body)
    if (!force && inflight.current?.key === key) return inflight.current.promise
    const cur = runRef.current
    if (!force && cur.status === 'ok' && cur.key === key && Date.now() - Date.parse(cur.ranAt) < 5 * 60e3) return cur.result
    inflight.current?.ctrl.abort()
    const ctrl = new AbortController()
    setJourney(j)
    write('hawa.journey', j, 'session')
    setRun({ status: 'loading', result: null, error: null, ranAt: null, journey: j, key })
    const promise = (async () => {
      try {
        const result = await api.compare(body, { signal: ctrl.signal })
        if (ctrl.signal.aborted) return null
        setRun({ status: 'ok', result, error: null, ranAt: new Date().toISOString(), journey: j, key })
        setSelectedRoute(result.comparison?.recommended_route === 'cleanest' && result.cleanest_route ? 'cleanest' : 'fastest')
        write('hawa.hasResult', true, 'session')
        return result
      } catch (error) {
        if (ctrl.signal.aborted && error?.name !== 'ApiError') return null
        setRun({ status: 'error', result: null, error, ranAt: null, journey: j, key })
        write('hawa.hasResult', false, 'session')
        if (error?.kind === 'offline') checkHealth()
        return null
      } finally {
        if (inflight.current?.ctrl === ctrl) inflight.current = null
      }
    })()
    inflight.current = { ctrl, key, promise }
    return promise
  }, [checkHealth, setRun])

  /** Pages that need a result call this: after a reload it re-runs the last journey once. */
  const ensureResult = useCallback(() => {
    if (run.status === 'idle' && read('hawa.hasResult', false, 'session') && read('hawa.journey', null, 'session')) {
      compare(read('hawa.journey', null, 'session'))
    }
  }, [run.status, compare])

  const reset = useCallback(() => {
    inflight.current?.ctrl.abort()
    setRun({ status: 'idle', result: null, error: null, ranAt: null, journey: null })
    write('hawa.hasResult', false, 'session')
    const fresh = defaultJourney()
    setJourney(fresh)
    write('hawa.journey', fresh, 'session')
  }, [])

  // ---------------------------------------------------------------- saved journeys (this browser only)
  const [saved, setSaved] = useState(() => read('hawa.saved', []))
  const saveJourney = useCallback((j, label) => {
    setSaved((list) => {
      const entry = { id: Date.now().toString(36), label, origin: j.origin, destination: j.destination, time: j.time, savedAt: new Date().toISOString() }
      const next = [entry, ...list.filter((s) => s.label !== label)].slice(0, 8)
      write('hawa.saved', next)
      return next
    })
  }, [])
  const removeSaved = useCallback((id) => {
    setSaved((list) => {
      const next = list.filter((s) => s.id !== id)
      write('hawa.saved', next)
      return next
    })
  }, [])

  const value = useMemo(
    () => ({
      health, checkHealth, meta, loadMeta, journey, setJourney, run, runRef, compare, ensureResult, reset,
      saved, saveJourney, removeSaved, selectedRoute, setSelectedRoute, mapOverlay, setMapOverlay,
    }),
    [health, checkHealth, meta, loadMeta, journey, run, compare, ensureResult, reset, saved, saveJourney, removeSaved, selectedRoute, mapOverlay]
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export const useHawa = () => useContext(Ctx)
