import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Maximize2, Mic, MicOff, Minimize2, PhoneOff, X } from 'lucide-react'
import { useHawa } from '../../lib/journey'
import { useVoiceAgent } from '../../lib/voice'
import { PAGE_NAMES, buildClientTools, summarizeResult } from '../../lib/voiceTools'
import { onVoiceRequest, publishVoiceState } from '../../lib/voiceBus'
import { setSettings, useSettings } from '../../lib/settings'

const LABEL = {
  idle: 'Ready when you are',
  checking: 'Checking the voice set-up…',
  permission: 'Waiting for microphone permission…',
  authorising: 'Getting a secure session…',
  connecting: 'Connecting to Hawa Assistant…',
  listening: 'Listening',
  thinking: 'Working on it',
  speaking: 'Speaking',
  ended: 'Conversation ended',
  error: 'Something went wrong',
  unconfigured: 'Voice assistant not set up yet',
}

const TOOL_LABEL = {
  plan_route: 'Planned the journey',
  compare_routes: 'Compared routes',
  select_route: 'Highlighted a route',
  evaluate_departure: 'Opened departure windows',
  set_departure_time: 'Changed the departure time',
  swap_direction: 'Reversed the journey',
  navigate_to_page: 'Opened a page',
  get_route_insights: 'Showed PM2.5 along the route',
  explain_result: 'Read the explanation',
  get_forecast_status: 'Checked the air-quality data',
  get_benchmark: 'Read the benchmark',
  update_accessibility_settings: 'Changed a setting',
  get_accessibility_settings: 'Read the settings',
  get_app_context: 'Read the screen',
  save_journey: 'Saved the journey',
  start_onboarding_tour: 'Opened the tour',
  go_back: 'Went back',
}

const EXAMPLES = [
  'Plan my journey from Bandra to Goregaon.',
  'Is it better to leave now or later?',
  'Show me the pollution levels along the route.',
  'Why is this route better?',
  'Open the insights page.',
  'Are these readings reliable?',
]

function Orb({ phase, big = false }) {
  return (
    <div className={`vorb vorb--${phase}${big ? ' vorb--big' : ''}`} aria-hidden="true">
      <span className="vorb__ring" />
      <span className="vorb__ring vorb__ring--2" />
      <span className="vorb__core">
        {phase === 'thinking' ? (
          <span className="vorb__dots">
            <i />
            <i />
            <i />
          </span>
        ) : (
          <span className="vorb__bars">
            {[0, 1, 2, 3, 4].map((n) => (
              <i key={n} style={{ '--n': n }} />
            ))}
          </span>
        )}
      </span>
    </div>
  )
}

/**
 * Hawa Assistant: a real ElevenLabs voice conversation that can operate the whole website.
 * Opened from the mic in the bottom dock (or Alt+V). Nothing is simulated: without credentials it says so.
 */
export default function VoiceAssistant({ navigate, openTour, setMapOverlay }) {
  const [open, setOpen] = useState(false)
  const [compact, setCompact] = useState(false)
  const hawa = useHawa()
  const settings = useSettings()
  const location = useLocation()
  const listRef = useRef(null)

  // Tools read the app through this ref, so they always act on the current state.
  const live = useRef({})
  live.current = { hawa, navigate, pathname: location.pathname, openTour, setMapOverlay }
  const tools = useMemo(() => buildClientTools(() => live.current), [])
  // Test hook: with localStorage "hawa.debugTools" = "1", the exact client tools the voice agent uses are
  // exposed as window.hawaVoiceTools, so the full voice workflow can be exercised without a microphone.
  useEffect(() => {
    try {
      if (localStorage.getItem('hawa.debugTools') === '1') window.hawaVoiceTools = tools
    } catch {
      /* storage blocked */
    }
    return () => {
      if (window.hawaVoiceTools === tools) delete window.hawaVoiceTools
    }
  }, [tools])
  const getContext = useCallback(() => {
    const { hawa: h, pathname } = live.current
    const r = h.runRef.current
    return {
      current_page: PAGE_NAMES[pathname.replace(/\/$/, '') || '/'] || pathname,
      data_mode: h.health.data?.data_mode || null,
      planner_journey: { origin: h.journey.origin?.name, destination: h.journey.destination?.name, time_ist: h.journey.time },
      route_result: r.status === 'ok' ? 'available (call get_app_context for numbers)' : r.status,
    }
  }, [])

  const agent = useVoiceAgent({ getContext, tools })

  useEffect(() => publishVoiceState({ phase: agent.phase, live: agent.live, mounted: true }), [agent.phase, agent.live])
  useEffect(() => () => publishVoiceState({ phase: 'idle', live: false, mounted: false }), [])

  // Dock mic / Alt+V
  const agentRef = useRef(agent)
  agentRef.current = agent
  useEffect(
    () =>
      onVoiceRequest((action) => {
        const a = agentRef.current
        const busyNow = ['checking', 'permission', 'authorising', 'connecting'].includes(a.phase)
        if (action === 'open') return setOpen(true)
        if (action === 'stop' || (action === 'toggle' && a.live)) return a.end()
        if (busyNow) return setOpen(true)
        setOpen(true)
        a.start()
      }),
    []
  )
  useEffect(() => {
    if (!settings.voiceShortcut) return undefined
    const onKey = (e) => {
      if (e.altKey && (e.key === 'v' || e.key === 'V')) {
        e.preventDefault()
        window.dispatchEvent(new CustomEvent('hawa:voice', { detail: { action: 'toggle' } }))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [settings.voiceShortcut])

  // Arrived from the landing page dock with "start the assistant"
  useEffect(() => {
    if (location.state?.voice === 'start') {
      navigate(location.pathname, { replace: true, state: null })
      setOpen(true)
      agentRef.current.start()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Keep the agent's picture of the screen current (real numbers only).
  useEffect(() => {
    if (agent.live && hawa.run.status === 'ok')
      agent.sendContext(`A new route comparison result is on screen: ${JSON.stringify(summarizeResult(hawa.run.result))}`)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hawa.run.result])
  useEffect(() => {
    if (agent.live) agent.sendContext(`The user is now on the ${PAGE_NAMES[location.pathname.replace(/\/$/, '') || '/'] || location.pathname} page.`)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname])

  // voice activity animation from real input/output levels
  useEffect(() => {
    if (!agent.live) return undefined
    let raf
    const { levels } = agent
    const tick = () => {
      const { input, output } = levels()
      const lvl = agent.phase === 'speaking' ? output : input
      document.querySelectorAll('.vorb').forEach((el) => el.style.setProperty('--lvl', Math.min(1, lvl * 1.8).toFixed(3)))
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [agent.live, agent.phase, agent.levels])

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [agent.transcript])

  useEffect(() => {
    if (!open) return undefined
    const esc = (e) => e.key === 'Escape' && (settings.handsFree && agent.live ? setSettings({ handsFree: false }) : setOpen(false))
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [open, settings.handsFree, agent.live])

  const busy = ['checking', 'permission', 'authorising', 'connecting'].includes(agent.phase)
  const lastAgent = [...agent.transcript].reverse().find((m) => m.role === 'agent')
  const lastUser = [...agent.transcript].reverse().find((m) => m.role === 'user')
  const toolChip = agent.lastTool && Date.now() - agent.lastTool.at < 8000 ? agent.lastTool : null

  return (
    <>
      <p className="sr-only" role="status" aria-live="polite">
        {agent.live || busy ? `Hawa Assistant: ${LABEL[agent.phase]}` : ''}
      </p>

      {/* Hands-free "drive" view: big type, big buttons, minimal reading. */}
      <AnimatePresence>
        {settings.handsFree && agent.live && open && (
          <motion.section
            className="vdrive"
            role="dialog"
            aria-modal="true"
            aria-label="Hawa Assistant hands-free view"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <Orb big phase={agent.phase} />
            <p className="vdrive__state">{LABEL[agent.phase]}</p>
            {lastUser && <p className="vdrive__you">“{lastUser.text}”</p>}
            {lastAgent && <p className="vdrive__agent">{lastAgent.text}</p>}
            {toolChip && <p className="vchip">{TOOL_LABEL[toolChip.name] || toolChip.name}</p>}
            <div className="vdrive__actions">
              <button type="button" className="vbig" onClick={agent.toggleMute} aria-pressed={agent.muted}>
                {agent.muted ? <MicOff aria-hidden="true" /> : <Mic aria-hidden="true" />} {agent.muted ? 'Unmute' : 'Mute'}
              </button>
              <button type="button" className="vbig vbig--end" onClick={agent.end}>
                <PhoneOff aria-hidden="true" /> End
              </button>
              <button type="button" className="vbig vbig--ghost" onClick={() => setSettings({ handsFree: false })}>
                <Minimize2 aria-hidden="true" /> Small view
              </button>
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {open && !(settings.handsFree && agent.live) && (
          <motion.section
            id="hawa-voice"
            className={`vpanel${compact ? ' vpanel--compact' : ''}`}
            role="dialog"
            aria-label="Hawa Assistant voice conversation"
            initial={{ opacity: 0, y: 24, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 16, scale: 0.98 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
          >
            <header className="vpanel__head">
              <div>
                <strong>Hawa Assistant</strong>
                <span>Operate Hawa Mode by voice · English, Hindi, Marathi</span>
              </div>
              <div className="vpanel__tools">
                <button type="button" className="vpanel__x" onClick={() => setCompact((c) => !c)} aria-label={compact ? 'Expand the assistant panel' : 'Shrink the assistant panel'}>
                  {compact ? <Maximize2 size={16} aria-hidden="true" /> : <Minimize2 size={16} aria-hidden="true" />}
                </button>
                <button type="button" className="vpanel__x" onClick={() => setOpen(false)} aria-label="Close the assistant panel (the conversation keeps running)">
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            </header>

            <Orb phase={agent.phase} />
            <p className="vstate" aria-hidden="true">
              {LABEL[agent.phase]}
              {agent.muted && agent.live ? ' · microphone muted' : ''}
            </p>
            {toolChip && (
              <p className={`vchip${toolChip.ok ? '' : ' vchip--warn'}`} role="status">
                {TOOL_LABEL[toolChip.name] || toolChip.name}
                {toolChip.ok ? '' : ' — needs attention'}
              </p>
            )}

            {agent.phase === 'unconfigured' && (
              <div className="vnote">
                <p>The server has no ElevenLabs credentials yet, so the assistant cannot connect. Nothing is simulated.</p>
                <ol>
                  <li>
                    Double-click <code>SETUP_VOICE_ASSISTANT.bat</code> and paste your ElevenLabs API key and Agent ID.
                  </li>
                  <li>It configures the agent (prompt, tools, languages) for you. Then press “Check again”.</li>
                </ol>
                <p>
                  Details: <a href="/app/help#voice">Help → Voice assistant</a>.
                </p>
              </div>
            )}
            {agent.phase === 'error' && (
              <div className="vnote vnote--error" role="alert">
                <p>{agent.error}</p>
              </div>
            )}

            {!compact && agent.transcript.length > 0 && (
              <ol ref={listRef} className="vlog" aria-label="Conversation transcript">
                {agent.transcript.map((m) => (
                  <li key={m.at + m.text} className={`vlog__${m.role}`}>
                    <span>{m.role === 'agent' ? 'Hawa' : 'You'}</span>
                    {m.text}
                  </li>
                ))}
              </ol>
            )}

            {!compact && !agent.live && !busy && agent.phase !== 'unconfigured' && (
              <div className="vhint">
                <p>Say what you want — the assistant does it on screen:</p>
                <ul>
                  {EXAMPLES.map((x) => (
                    <li key={x}>“{x}”</li>
                  ))}
                </ul>
                <p className="muted small">Shortcut: Alt + V starts or ends a conversation. No medical advice; route numbers always come from the Hawa Mode server.</p>
              </div>
            )}

            <div className="vpanel__actions">
              {agent.live ? (
                <>
                  <button type="button" className={`abtn ${agent.muted ? 'abtn--gold' : 'abtn--ghost'}`} onClick={agent.toggleMute} aria-pressed={agent.muted}>
                    {agent.muted ? 'Unmute' : 'Mute'}
                  </button>
                  <button type="button" className="abtn abtn--ghost" onClick={() => setSettings({ handsFree: true })}>
                    Hands-free view
                  </button>
                  <button type="button" className="abtn abtn--solid" onClick={agent.end}>
                    End
                  </button>
                </>
              ) : (
                <button type="button" className="abtn abtn--solid" onClick={agent.start} disabled={busy}>
                  {busy ? 'Starting…' : agent.phase === 'ended' || agent.phase === 'error' ? 'Start again' : agent.phase === 'unconfigured' ? 'Check again' : 'Start conversation'}
                </button>
              )}
            </div>
            <p className="vfoot">The microphone is used only after you start. Audio goes to ElevenLabs for this conversation.</p>
          </motion.section>
        )}
      </AnimatePresence>
    </>
  )
}
