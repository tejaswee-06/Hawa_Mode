import { useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../lib/api'
import { Card, ErrorPanel, PageHead, Spinner, Stagger } from '../components/app/ui'

const KINDS = [
  { k: 'general', label: 'General enquiry', hint: 'Questions about Hawa Mode.', placeholder: 'What would you like to know?' },
  { k: 'issue', label: 'Report an issue', hint: 'Tell us if something is not working.', placeholder: 'What happened, on which page, and what did you expect?' },
  { k: 'feature', label: 'Suggest a feature', hint: 'Ideas for future improvements.', placeholder: 'What would make Hawa Mode more useful for you?' },
  { k: 'feedback', label: 'Feedback', hint: 'How was your experience?', placeholder: 'What worked well, and what could be better?' },
]

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const empty = { name: '', email: '', message: '', page: '', rating: 0 }

export default function ContactPage() {
  const { state } = useLocation()
  const [kind, setKind] = useState(state?.kind || 'general')
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [send, setSend] = useState({ status: 'idle' })
  const k = KINDS.find((x) => x.k === kind)
  const set = (f) => (e) => setForm((v) => ({ ...v, [f]: e.target.value }))

  const submit = async (e) => {
    e.preventDefault()
    const errs = {}
    if (!form.name.trim()) errs.name = 'Enter your name.'
    if (!EMAIL.test(form.email.trim())) errs.email = 'Enter a valid email address so the team can reply.'
    if (form.message.trim().length < 10) errs.message = 'Write at least 10 characters.'
    if (kind === 'feedback' && !form.rating) errs.rating = 'Choose a rating.'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSend({ status: 'sending' })
    try {
      const res = await api.feedback({
        kind,
        name: form.name.trim(),
        email: form.email.trim(),
        message: form.message.trim(),
        page: form.page.trim() || null,
        rating: kind === 'feedback' ? form.rating : null,
      })
      setSend({ status: 'sent', res })
      setForm(empty)
    } catch (error) {
      setSend({ status: 'error', error })
    }
  }

  return (
    <div className="page">
      <PageHead eyebrow="Contact & feedback" title="We'd love to" em="hear from you.">
        Questions, suggestions or a bug? Messages are saved on the Hawa Mode server that runs this site, where the team reads them. No email is sent
        automatically.
      </PageHead>

      <Stagger className="grid grid--contact">
        <Card title="What is this about?">
          <div className="kindlist" role="tablist" aria-label="Message type">
            {KINDS.map((x) => (
              <button
                key={x.k}
                type="button"
                role="tab"
                aria-selected={kind === x.k}
                className={kind === x.k ? 'is-on' : ''}
                onClick={() => {
                  setKind(x.k)
                  setSend({ status: 'idle' })
                }}
              >
                <strong>{x.label}</strong>
                <span>{x.hint}</span>
              </button>
            ))}
          </div>
          <div className="mission">
            <strong>Our mission</strong>
            <p>Making air-quality awareness part of everyday travel decisions.</p>
          </div>
        </Card>

        <Card title={k.label}>
          {send.status === 'sent' ? (
            <div className="state state--ok" role="status">
              <strong>Thank you — your message was saved.</strong>
              <p>
                Reference <code>{send.res.id}</code>. It is stored in <code>{send.res.stored_in}</code>.
              </p>
              <button type="button" className="abtn abtn--ghost" onClick={() => setSend({ status: 'idle' })}>
                Send another message
              </button>
            </div>
          ) : (
            <form className="cform" onSubmit={submit} noValidate>
              <label className={`field${errors.name ? ' has-error' : ''}`}>
                <span className="field__label">Your name</span>
                <input value={form.name} onChange={set('name')} autoComplete="name" maxLength={80} />
                {errors.name && <span className="field__error">{errors.name}</span>}
              </label>
              <label className={`field${errors.email ? ' has-error' : ''}`}>
                <span className="field__label">Email address</span>
                <input type="email" value={form.email} onChange={set('email')} autoComplete="email" maxLength={200} />
                {errors.email && <span className="field__error">{errors.email}</span>}
              </label>
              {kind === 'issue' && (
                <label className="field">
                  <span className="field__label">Which page? (optional)</span>
                  <input value={form.page} onChange={set('page')} placeholder="e.g. Route comparison" maxLength={200} />
                </label>
              )}
              {kind === 'feedback' && (
                <fieldset className={`field rating${errors.rating ? ' has-error' : ''}`}>
                  <legend className="field__label">Your rating</legend>
                  <div>
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button key={n} type="button" aria-pressed={form.rating === n} aria-label={`${n} out of 5`} className={form.rating >= n ? 'is-on' : ''} onClick={() => setForm((v) => ({ ...v, rating: n }))}>
                        ★
                      </button>
                    ))}
                  </div>
                  {errors.rating && <span className="field__error">{errors.rating}</span>}
                </fieldset>
              )}
              <label className={`field${errors.message ? ' has-error' : ''}`}>
                <span className="field__label">Your message</span>
                <textarea rows={6} value={form.message} onChange={set('message')} placeholder={k.placeholder} maxLength={4000} />
                {errors.message && <span className="field__error">{errors.message}</span>}
              </label>
              {send.status === 'error' && <ErrorPanel error={send.error} title="Your message was not saved" />}
              <button type="submit" className="abtn abtn--solid abtn--lg" disabled={send.status === 'sending'}>
                {send.status === 'sending' ? (
                  <>
                    <Spinner /> Sending…
                  </>
                ) : (
                  'Send message →'
                )}
              </button>
            </form>
          )}
        </Card>
      </Stagger>
    </div>
  )
}
