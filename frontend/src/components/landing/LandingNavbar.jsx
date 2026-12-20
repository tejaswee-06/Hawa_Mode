import { useEffect, useState } from 'react'
import { useUI } from '../../lib/store'
import { scrollToTarget } from '../../lib/scroll'
import { LINKS } from '../../config'
import { Wordmark } from './HawaMark'

/**
 * Landing-page brand bar: wordmark + one call to action.
 * Navigation (page sections and every app destination) lives in the fixed bottom dock
 * (components/global/Dock.jsx), the single navigation bar of the whole website.
 */
export default function LandingNavbar() {
  const { theme } = useUI()
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 40)
    on()
    window.addEventListener('scroll', on, { passive: true })
    return () => window.removeEventListener('scroll', on)
  }, [])

  return (
    <header className={`nav nav--${theme}${scrolled ? ' is-scrolled' : ''}`}>
      <a
        href="#top"
        className="nav__logo"
        onClick={(e) => {
          e.preventDefault()
          scrollToTarget('top')
        }}
        aria-label="Hawa Mode — back to the top"
      >
        <Wordmark />
      </a>
      <a href={LINKS.app} className="nav__cta nav__cta--solo">
        Plan your journey
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
      </a>
    </header>
  )
}
