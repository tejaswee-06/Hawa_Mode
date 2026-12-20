import { useEffect } from 'react'
import { ScrollTrigger } from '../lib/gsap'
import { initSmoothScroll } from '../lib/scroll'
import { setUI } from '../lib/store'
import LandingNavbar from '../components/landing/LandingNavbar'
import ScrollProgress from '../components/landing/ScrollProgress'
import LandingFooter from '../components/landing/LandingFooter'
import HeroSection from '../scenes/HeroSection'
import UrbanRealitySection from '../scenes/UrbanRealitySection'
import IntroductionSection from '../scenes/IntroductionSection'
import HowItWorksSection from '../scenes/HowItWorksSection'
import RouteShowcaseSection from '../scenes/RouteShowcaseSection'
import DeparturePlannerSection from '../scenes/DeparturePlannerSection'
import CityInsightsSection from '../scenes/CityInsightsSection'
import TechnologySection from '../scenes/TechnologySection'
import FinalCTASection from '../scenes/FinalCTASection'

/*
 * Hawa Mode landing page (route "/"). The application lives under /app; every "Plan your journey"
 * button goes to LINKS.app (see src/config.js).
 */
export default function LandingPage() {
  useEffect(() => {
    const stop = initSmoothScroll()

    // Nav colour + scene counter follow whichever section sits under the nav bar.
    const triggers = [...document.querySelectorAll('[data-theme][data-scene], .footer')].map((el) =>
      ScrollTrigger.create({
        trigger: el.parentElement?.classList.contains('pin-spacer') ? el.parentElement : el,
        start: 'top 40px',
        end: 'bottom 40px',
        onToggle: (s) => s.isActive && setUI({ theme: el.dataset.theme, scene: +(el.dataset.scene || 9) }),
      })
    )

    const refresh = () => {
      ScrollTrigger.sort()
      ScrollTrigger.refresh()
    }
    document.fonts?.ready.then(refresh)
    window.addEventListener('load', refresh)
    return () => {
      stop()
      triggers.forEach((t) => t.kill())
      window.removeEventListener('load', refresh)
    }
  }, [])

  return (
    <>
      <a className="skip-link" href="#reality">
        Skip to content
      </a>
      <LandingNavbar />
      <ScrollProgress />
      <main>
        <HeroSection />
        <UrbanRealitySection />
        <IntroductionSection />
        <HowItWorksSection />
        <RouteShowcaseSection />
        <DeparturePlannerSection />
        <CityInsightsSection />
        <TechnologySection />
        <FinalCTASection />
      </main>
      <LandingFooter />
      <div className="grain" aria-hidden="true" />
    </>
  )
}
