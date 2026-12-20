import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { replayTour } from '../lib/onboarding'
import { Card, Chip, PageHead, Stagger } from '../components/app/ui'

const GUIDE = [
  {
    q: 'How do I plan a journey?',
    a: (
      <>
        Open the <Link to="/app">Planner</Link>, choose where you start and where you are going, pick a date and a time (Mumbai time, IST) and press{' '}
        <em>Find routes</em>. You can also enter exact coordinates inside the corridor.
      </>
    ),
  },
  {
    q: 'Which places are supported?',
    a: 'The pilot covers the Bandra West ↔ Goregaon West corridor in Mumbai. The named places are approximate locality points; any coordinate within about 1 km of the corridor road graph also works. Points further away are rejected by the server.',
  },
  {
    q: 'What is the difference between the fastest and the lowest-exposure route?',
    a: 'The fastest route minimises modelled travel time. The lowest-exposure route minimises the estimated PM2.5 concentration multiplied by the time spent on each road. They can be the same path. A route is only called “lower exposure” when the difference is bigger than the 10% uncertainty band.',
  },
  {
    q: 'What does the exposure index mean?',
    a: 'It is an estimated concentration-time index in µg·h/m³: modelled PM2.5 (µg/m³) × hours on each road segment, added up along the route. Use it to compare options. It is not an inhaled dose, not a medical measure and not a health-risk score.',
  },
  {
    q: 'Why is the lowest-exposure route sometimes “unavailable”?',
    a: 'It needs a PM2.5 forecast for your departure time. If the server has no data for that hour (no internet, data too old, or a time outside the forecast horizon), Hawa Mode shows only the fastest route instead of inventing a value.',
  },
  {
    q: 'How does the departure planner work?',
    a: (
      <>
        Together with every route comparison, the server scores the next six hourly departure times. The <Link to="/app/departure">Departure planner</Link> shows
        them, highlights the lowest modelled exposure, and lets you recalculate the journey for any window.
      </>
    ),
  },
  {
    q: 'How accurate is the air-quality data?',
    a: 'PM2.5 comes from the Open-Meteo / CAMS global model, with a grid of about 45 km. One cell can cover the whole corridor, so differences between routes come mainly from road-type multipliers. It is a regional estimate, not a street sensor.',
  },
  {
    q: 'What is “demo mode” (fixture data)?',
    a: 'If the real Mumbai road graph has not been built, the server can run on a synthetic graph and synthetic PM2.5 values. Everything is labelled “Fixture · synthetic”. It shows how the app works; the numbers are not about Mumbai.',
  },
]

const TROUBLE = [
  ['“The Hawa Mode server is not reachable”', 'Start the server with START_HAWA_MODE.bat and keep its window open. Then reload the page.'],
  ['“Road graph not found” (503)', 'Run START_HAWA_MODE.bat and choose option 1 to build the real graph (needs internet), or option 2 for demo mode.'],
  ['A point is rejected (422)', 'It is more than 1 km from the corridor road graph. Pick a place between Bandra West and Goregaon West.'],
  ['The map has no background', 'Map tiles come from openstreetmap.org and need internet. The routes are still drawn.'],
  ['The voice assistant does not start', 'Run SETUP_VOICE_ASSISTANT.bat and paste your ElevenLabs API key and Agent ID; it configures the agent for you. Then allow the microphone in your browser (Chrome, Edge or Firefox at http://127.0.0.1:8000).'],
]

function VoiceSetupStatus() {
  const [s, setS] = useState(null)
  useEffect(() => {
    api.voiceStatus().then(setS).catch(() => setS({ offline: true }))
  }, [])
  if (!s) return <p className="muted">Checking…</p>
  if (s.offline) return <p className="muted">The server is offline, so the voice set-up cannot be checked.</p>
  return (
    <ul className="checks">
      <li className={s.api_key_set ? 'ok' : 'no'}>ELEVENLABS_API_KEY {s.api_key_set ? 'is set on the server' : 'is missing'}</li>
      <li className={s.agent_id_set ? 'ok' : 'no'}>ELEVENLABS_AGENT_ID {s.agent_id_set ? 'is set on the server' : 'is missing'}</li>
      <li className={s.agent_provisioned ? 'ok' : 'no'}>
        {s.agent_provisioned ? `Agent prompt and 17 tools configured (${s.agent_provisioned_at})` : 'Agent not configured by Hawa Mode yet — run SETUP_VOICE_ASSISTANT.bat'}
      </li>
      <li className={s.configured ? 'ok' : 'no'}>{s.configured ? 'The Hawa Assistant can connect.' : s.how_to_fix}</li>
    </ul>
  )
}

export default function HelpPage() {
  const [open, setOpen] = useState(0)
  return (
    <div className="page">
      <PageHead
        eyebrow="Help & user guide"
        title="Everything you need to"
        em="get around."
        actions={
          <button type="button" className="abtn abtn--solid" onClick={replayTour}>
            Take the tour again
          </button>
        }
      />

      <div className="grid grid--help">
        <section aria-labelledby="guide-h">
          <h2 id="guide-h" className="section-title">
            User guide
          </h2>
          <div className="faq">
            {GUIDE.map((g, i) => (
              <div key={g.q} className={`faq__item${open === i ? ' is-open' : ''}`}>
                <h3>
                  <button type="button" aria-expanded={open === i} aria-controls={`faq-${i}`} onClick={() => setOpen(open === i ? -1 : i)}>
                    {g.q}
                    <span aria-hidden="true">{open === i ? '–' : '+'}</span>
                  </button>
                </h3>
                <div id={`faq-${i}`} className="faq__a" hidden={open !== i}>
                  <p>{g.a}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        <Stagger className="help-side">
          <Card id="voice" title="Hawa Assistant (voice)" chip={<Chip tone="sage">ElevenLabs</Chip>}>
            <p>
              Press the <strong>microphone</strong> in the bottom dock (or <kbd>Alt</kbd> + <kbd>V</kbd>) and allow the microphone. Then just say what you
              want — the assistant operates the website for you, like an in-car assistant:
            </p>
            <ul className="ticks">
              <li>“Plan my journey from Bandra to Goregaon at 6 pm.”</li>
              <li>“Show me the route with lower PM2.5 exposure.” · “Is it better to leave now or later?”</li>
              <li>“Show me the pollution levels along the route.” · “Are these readings reliable?”</li>
              <li>“Take me to the departure planner.” · “Make the text bigger.” · “Go back.”</li>
            </ul>
            <p className="muted small">
              It plans routes, compares them, opens pages, changes the departure time and settings, and reads out only the numbers the Hawa Mode server
              computed. English, Hindi and Marathi. No medical advice. Turn on <a href="/app/settings#voice-settings">Hands-free view</a> for large text and
              buttons.
            </p>
            <VoiceSetupStatus />
          </Card>
          <Card title="Keyboard">
            <ul className="ticks">
              <li>
                <kbd>Tab</kbd> moves through every control; focus is always visible.
              </li>
              <li>
                In the tour: <kbd>←</kbd> <kbd>→</kbd> to move, <kbd>Esc</kbd> to close.
              </li>
              <li>
                On the departure chart: <kbd>Tab</kbd> to a window, <kbd>Enter</kbd> to select it.
              </li>
            </ul>
          </Card>
        </Stagger>
      </div>

      <section className="about-sec" aria-labelledby="trouble-h">
        <h2 id="trouble-h" className="section-title">
          Troubleshooting
        </h2>
        <dl className="trouble">
          {TROUBLE.map(([t, d]) => (
            <div key={t}>
              <dt>{t}</dt>
              <dd>{d}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="privacy" className="about-sec" aria-labelledby="privacy-h">
        <h2 id="privacy-h" className="section-title">
          Privacy
        </h2>
        <div className="prose">
          <p>Hawa Mode has no user accounts. What is stored, and where:</p>
          <ul className="ticks">
            <li>In your browser: whether you finished the tour, your saved journeys and your current journey. Clear them by clearing this site's data.</li>
            <li>
              On the Hawa Mode server: messages you send from the contact page (<code>backend/data/feedback/feedback.jsonl</code>). Journeys you compare are not
              stored.
            </li>
            <li>
              Voice: when you start the Hawa Assistant, your microphone audio goes to ElevenLabs for that conversation, under ElevenLabs' terms and the
              settings of the team's ElevenLabs agent. Nothing is recorded until you press Start.
            </li>
            <li>Map tiles are loaded from openstreetmap.org.</li>
          </ul>
          <p>
            Questions? Use the <Link to="/app/contact">contact page</Link>.
          </p>
        </div>
      </section>
    </div>
  )
}
