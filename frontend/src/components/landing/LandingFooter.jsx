import { Wordmark } from './HawaMark'
import { scrollToTarget } from '../../lib/scroll'
import { LINKS } from '../../config'

export default function LandingFooter() {
  const go = (to) => (e) => {
    e.preventDefault()
    scrollToTarget(to)
  }
  return (
    <footer className="footer" data-theme="dark">
      <div className="footer__top">
        <div>
          <Wordmark />
          <p className="footer__promise">
            Travel smarter. <em>Breathe better.</em>
          </p>
        </div>
        <nav className="footer__links" aria-label="Footer">
          <div>
            <h3>Explore</h3>
            <a href="#top" onClick={go('top')}>Home</a>
            <a href="#how" onClick={go('how')}>How it works</a>
            <a href="#intro" onClick={go('intro')}>About</a>
            <a href="#technology" onClick={go('technology')}>Technology</a>
          </div>
          <div>
            <h3>Hawa Mode</h3>
            <a href={LINKS.app}>Plan your journey</a>
            <a href={LINKS.contact}>Contact</a>
            <a href={LINKS.help}>Help</a>
            <a href={LINKS.privacy}>Privacy</a>
          </div>
        </nav>
      </div>
      <p className="footer__note">
        Routes, durations, distances, exposure scores and air-quality figures shown on this page are illustrative examples, not live
        measurements or medical advice. Exposure values are estimates. Your route choice is always yours.
      </p>
      <p className="footer__small">© 2026 Hawa Mode · Team TwoPointers · Made in Mumbai</p>
    </footer>
  )
}
