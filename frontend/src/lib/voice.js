/**
 * Hawa Assistant: an ElevenLabs Agents voice conversation in the browser.
 *
 * Flow (no secret ever reaches the browser):
 *   1. GET  /api/voice/status      → is the server configured (API key + agent id in backend/.env)?
 *   2. getUserMedia                → microphone permission, asked only when the user presses Start
 *   3. GET  /api/voice/signed-url  → the server asks ElevenLabs for a short-lived signed URL
 *   4. Conversation.startSession({ signedUrl, connectionType: 'websocket', clientTools, callbacks })
 *
 * Client tools (lib/voiceTools.js, specs in lib/voiceToolSpecs.js) let the agent operate the whole
 * website: plan and compare routes, select a route, evaluate departures, open pages, change settings.
 * scripts/setup_voice_agent.py registers the same tools on the ElevenLabs agent automatically.
 * The agent never has to guess route numbers: tools return the backend's real result.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'

export { PAGES, summarizeResult } from './voiceTools'

function micError(err) {
  const name = err?.name || ''
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'Microphone access is blocked. Allow the microphone for this site in your browser (the icon in the address bar), then press Start again.'
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'No microphone was found. Connect one and press Start again.'
  if (name === 'NotReadableError') return 'The microphone is busy in another app. Close that app and try again.'
  if (!navigator.mediaDevices?.getUserMedia)
    return 'This browser cannot use the microphone here. Open Hawa Mode at http://127.0.0.1:8000 or http://localhost:8000 in Chrome, Edge or Firefox.'
  return `The microphone could not be opened (${name || 'unknown error'}).`
}

export function useVoiceAgent({ getContext, tools }) {
  const [phase, setPhase] = useState('idle')
  const [error, setError] = useState(null)
  const [setup, setSetup] = useState(null)
  const [muted, setMuted] = useState(false)
  const [transcript, setTranscript] = useState([])
  const [lastTool, setLastTool] = useState(null)
  const conv = useRef(null)
  const thinking = useRef(false)
  const ctxRef = useRef(getContext)
  ctxRef.current = getContext
  const toolsRef = useRef(tools)
  toolsRef.current = tools

  const push = (role, text) => setTranscript((t) => [...t.slice(-30), { role, text, at: Date.now() }])

  const start = useCallback(async () => {
    setError(null)
    setSetup(null)
    setTranscript([])
    mutedRef.current = false
    setMuted(false)
    try {
      setPhase('checking')
      const status = await api.voiceStatus()
      if (!status.configured) {
        setSetup(status)
        setPhase('unconfigured')
        return
      }
      setPhase('permission')
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
        stream.getTracks().forEach((t) => t.stop())
      } catch (err) {
        setError(micError(err))
        setPhase('error')
        return
      }
      setPhase('authorising')
      const { signed_url: signedUrl } = await api.voiceSignedUrl()
      setPhase('connecting')
      const { Conversation } = await import('@elevenlabs/client')
      conv.current = await Conversation.startSession({
        signedUrl,
        connectionType: 'websocket',
        clientTools: wrapTools(toolsRef, (name, ok) => setLastTool({ name, ok, at: Date.now() })),
        onConnect: () => {
          setPhase('listening')
          try {
            conv.current?.sendContextualUpdate(`Current Hawa Mode app state: ${JSON.stringify(ctxRef.current())}`)
          } catch {
            /* the update is optional */
          }
        },
        onDisconnect: () => {
          conv.current = null
          thinking.current = false
          setPhase((p) => (p === 'error' ? p : 'ended'))
        },
        onError: (message) => {
          setError(typeof message === 'string' ? message : 'The voice connection reported an error.')
          setPhase('error')
        },
        onModeChange: ({ mode }) => {
          if (mode === 'speaking') {
            thinking.current = false
            setPhase('speaking')
          } else setPhase(thinking.current ? 'thinking' : 'listening')
        },
        onMessage: ({ message, role, source }) => {
          const who = role || (source === 'ai' ? 'agent' : 'user')
          if (!message) return
          push(who, message)
          if (who === 'user') {
            thinking.current = true
            setPhase((p) => (p === 'speaking' ? p : 'thinking'))
          } else thinking.current = false
        },
      })
    } catch (err) {
      conv.current = null
      setError(err?.howToFix ? `${err.message} ${err.howToFix}` : err?.message || 'Could not start the voice assistant.')
      setPhase('error')
    }
  }, [])

  const end = useCallback(async () => {
    try {
      await conv.current?.endSession()
    } catch {
      /* already closed */
    }
    conv.current = null
    setPhase('ended')
  }, [])

  const mutedRef = useRef(false)
  const toggleMute = useCallback(() => {
    const next = !mutedRef.current
    mutedRef.current = next
    try {
      conv.current?.setMicMuted(next)
    } catch {
      /* not connected */
    }
    setMuted(next)
  }, [])

  /** Tell a running conversation about a new route result (real numbers only). */
  const sendContext = useCallback((text) => {
    try {
      conv.current?.sendContextualUpdate(text)
    } catch {
      /* not connected */
    }
  }, [])

  const levels = useCallback(() => {
    const c = conv.current
    if (!c) return { input: 0, output: 0 }
    try {
      return { input: c.getInputVolume?.() || 0, output: c.getOutputVolume?.() || 0 }
    } catch {
      return { input: 0, output: 0 }
    }
  }, [])

  useEffect(() => () => void conv.current?.endSession().catch(() => {}), [])

  const live = ['listening', 'thinking', 'speaking'].includes(phase)
  return { phase, error, setup, muted, transcript, live, lastTool, start, end, toggleMute, sendContext, levels }
}

/* ----------------------------------------------------------------------------- tool wrapper */

/**
 * Wraps every client tool so that: (1) a thrown error becomes a readable tool response instead of a
 * silent failure; (2) the same tool with the same arguments called again within 1.5 s returns the
 * previous answer (stops accidental tool-call loops and duplicate API requests); (3) the UI can show
 * which tool ran.
 */
function wrapTools(toolsRef, onRun) {
  const recent = new Map()
  const out = {}
  for (const name of Object.keys(toolsRef.current || {})) {
    out[name] = async (params = {}) => {
      const key = `${name}:${JSON.stringify(params || {})}`
      const hit = recent.get(key)
      if (hit && Date.now() - hit.at < 1500) return hit.promise
      const promise = (async () => {
        try {
          const res = await toolsRef.current[name](params || {})
          onRun?.(name, !String(res).includes('"ok":false'))
          return typeof res === 'string' ? res : JSON.stringify(res)
        } catch (err) {
          onRun?.(name, false)
          return JSON.stringify({ ok: false, error: err?.message || `The ${name} tool failed.` })
        }
      })()
      recent.set(key, { at: Date.now(), promise })
      return promise
    }
  }
  return out
}
