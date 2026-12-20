import { Link } from 'react-router-dom'
import { Contrast, Gauge, Keyboard, Mic, Sparkles, Type } from 'lucide-react'
import { DEFAULT_SETTINGS, motionReduced, resetSettings, setSettings, useSettings } from '../lib/settings'
import { requestVoice, useVoiceState } from '../lib/voiceBus'
import { useToast } from '../lib/toast'
import { Card, PageHead, Stagger } from '../components/app/ui'

function Switch({ id, label, desc, checked, onChange }) {
  return (
    <div className="setting">
      <div className="setting__text" id={`${id}-label`}>
        <strong>{label}</strong>
        <span id={`${id}-desc`}>{desc}</span>
      </div>
      <button
        type="button"
        role="switch"
        className="switch"
        aria-checked={checked}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-desc`}
        onClick={() => onChange(!checked)}
      />
    </div>
  )
}

function Segmented({ id, label, desc, value, options, onChange }) {
  return (
    <div className="setting" role="group" aria-labelledby={`${id}-label`}>
      <div className="setting__text" id={`${id}-label`}>
        <strong>{label}</strong>
        <span>{desc}</span>
      </div>
      <div className="seg">
        {options.map((o) => (
          <button key={String(o.value)} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}>
            {o.label}
          </button>
        ))}
      </div>
    </div>
  )
}

export default function SettingsPage() {
  const s = useSettings()
  const voice = useVoiceState()
  const { push } = useToast()
  const set = (patch, msg) => {
    setSettings(patch)
    if (msg) push(msg, 'ok')
  }

  return (
    <div className="page">
      <PageHead eyebrow="Settings" title="Accessibility &" em="preferences.">
        Make Hawa Mode easier to see, read, hear and operate. Settings are saved in this browser only and apply to every page, including the voice assistant.
      </PageHead>

      <Stagger className="settings-grid">
        <Card title={<><Contrast size={18} aria-hidden="true" /> Seeing</>}>
          <Switch id="hc" label="High contrast" desc="Black-on-white text, stronger borders and focus rings." checked={s.highContrast} onChange={(v) => set({ highContrast: v }, v ? 'High contrast on.' : 'High contrast off.')} />
          <Switch id="ul" label="Underline links" desc="Makes every link recognisable without colour." checked={s.underlineLinks} onChange={(v) => set({ underlineLinks: v })} />
          <Segmented
            id="ts"
            label={<><Type size={16} aria-hidden="true" /> Text size</>}
            desc="Scales text across the site."
            value={s.textScale}
            options={[{ value: 1, label: 'A' }, { value: 1.15, label: 'A+' }, { value: 1.3, label: 'A++' }]}
            onChange={(v) => set({ textScale: v })}
          />
        </Card>

        <Card title={<><Gauge size={18} aria-hidden="true" /> Motion & effects</>}>
          <Segmented
            id="rm"
            label="Reduce motion"
            desc={`Follow your device, or force it. Currently: ${motionReduced(s) ? 'reduced' : 'full'} motion.`}
            value={s.reducedMotion}
            options={[{ value: 'system', label: 'Device' }, { value: 'reduce', label: 'Reduce' }, { value: 'allow', label: 'Allow' }]}
            onChange={(v) => set({ reducedMotion: v })}
          />
          <Switch
            id="fx"
            label={<><Sparkles size={16} aria-hidden="true" /> Visual effects</>}
            desc="Drifting particles and the cursor swarm behind the pages. Turn off to save battery."
            checked={s.effects}
            onChange={(v) => set({ effects: v })}
          />
        </Card>

        <Card title={<><Mic size={18} aria-hidden="true" /> Voice assistant</>} id="voice-settings">
          <Switch id="hf" label="Hands-free view" desc="While talking, show a large full-screen view with big buttons — handy on a car mount or from a distance." checked={s.handsFree} onChange={(v) => set({ handsFree: v })} />
          <Switch id="vk" label={<><Keyboard size={16} aria-hidden="true" /> Alt + V shortcut</>} desc="Start or end a conversation from anywhere with the keyboard." checked={s.voiceShortcut} onChange={(v) => set({ voiceShortcut: v })} />
          <Segmented
            id="lang"
            label="Explanation language"
            desc="Language of the written route explanation. The assistant also answers in Hindi or Marathi if you speak them."
            value={s.language}
            options={[{ value: 'en', label: 'English' }, { value: 'hinglish', label: 'Hinglish' }]}
            onChange={(v) => set({ language: v }, 'Applies to the next route comparison.')}
          />
          <div className="setting">
            <div className="setting__text">
              <strong>Talk to Hawa Assistant</strong>
              <span>{voice.live ? 'A conversation is running.' : 'Uses your microphone only after you press the button.'}</span>
            </div>
            <button type="button" className="abtn abtn--solid" onClick={() => requestVoice('toggle')}>
              {voice.live ? 'End conversation' : 'Start conversation'}
            </button>
          </div>
        </Card>

        <Card title="Keyboard & screen readers">
          <ul className="assumptions">
            <li>
              <span className="kbd">Tab</span> moves through every control; a gold ring shows where you are. The first Tab offers “Skip to content”.
            </li>
            <li>
              In the bottom dock, <span className="kbd">←</span> <span className="kbd">→</span> move between destinations; <span className="kbd">Esc</span> closes menus and panels.
            </li>
            <li>
              Route results are also given as a text table under the map, and charts have text summaries, so nothing depends on the map or on colour alone.
            </li>
            <li>The fastest route is drawn dashed and labelled “Fastest”; the lowest-exposure route is solid and labelled — not red/green only.</li>
          </ul>
          <p className="muted small">
            Something hard to use? <Link to="/app/contact">Tell us</Link>.
          </p>
        </Card>
      </Stagger>

      <div className="planner__actions" style={{ marginTop: 24 }}>
        <button
          type="button"
          className="abtn abtn--ghost"
          onClick={() => {
            resetSettings()
            push('Settings reset to defaults.', 'ok')
          }}
          disabled={JSON.stringify(s) === JSON.stringify(DEFAULT_SETTINGS)}
        >
          Reset to defaults
        </button>
      </div>
    </div>
  )
}
