import { useEffect, type ReactNode } from 'react'
import { ChevronDown } from 'lucide-react'
import Header from '@/sections/Header'
import Mascot from '@/sections/Mascot'
import TryIt from '@/sections/TryIt'
import FlipBookDialog from '@/components/FlipBookDialog'
import Family from '@/sections/Family'
import Shop from '@/sections/Shop'
import ProductPage from '@/sections/ProductPage'
import AppSection from '@/sections/AppSection'
import SupportedWorks from '@/sections/SupportedWorks'
import CreatorPartnerTeaser from '@/sections/CreatorPartnerTeaser'
import Faq from '@/sections/Faq'
import Contact from '@/sections/Contact'
import Footer from '@/sections/Footer'
import { trackPageView } from '@/data/analytics'
import CreatorPartnerPage from '@/pages/CreatorPartnerPage'
import { isCreatorPartnerPath } from '@/data/routes'
import { useLang } from '@/data/lang'
import { textsFor } from '@/data/texts'
import { retiredBookRedirects } from '@/data/retiredBookRedirects.mjs'
import { BOOKS, SITE } from '@/data/books'
import { bookIdFromLocation, bookPath, isBookPath } from '@/data/bookLink'
import CounterSelfTest from '@/components/CounterSelfTest'

function MoreInfo({label, children}: {label: string; children: ReactNode}) {
  return <details className="publisher-row" onToggle={event => {
    if (!event.currentTarget.open) event.currentTarget.querySelectorAll('video').forEach(video => video.pause())
  }}>
    <summary>{label}<ChevronDown size={19} aria-hidden /></summary>
    {children}
  </details>
}

export default function App() {
  const lang = useLang()
  const de = lang === 'de'
  const t = textsFor(lang)

  useEffect(() => {
    trackPageView()
    // Direkte Links öffnen auch den zugehörigen Informationsbereich.
    const revealTarget = () => {
      const target = document.getElementById(location.hash.slice(1))
      const row = target?.closest('details.publisher-row')
      if (row instanceof HTMLDetailsElement && target) {
        row.open = true
        requestAnimationFrame(() => target.scrollIntoView({behavior:'instant'}))
      }
    }
    revealTarget()
    window.addEventListener('hashchange', revealTarget)
    return () => window.removeEventListener('hashchange', revealTarget)
  }, [])

  if (SITE.creatorPartnerEnabled && isCreatorPartnerPath()) {
    return <CreatorPartnerPage />
  }

  // Eigene Produktseite je Buch (buch/<name>/); der alte Link ?buch=<id> führt dorthin weiter
  const retiredId = typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get('buch')
  const redirectId = retiredId && Object.hasOwn(retiredBookRedirects, retiredId) ? retiredBookRedirects[retiredId].target : null
  const linkedBook = BOOKS.find((book) => book.id === (redirectId ?? bookIdFromLocation()))
  if (linkedBook && !isBookPath()) {
    window.location.replace(bookPath(linkedBook))
    return null
  }
  if (linkedBook) {
    return (
      <div className="min-h-screen">
        <Header />
        <ProductPage book={linkedBook} />
        <Footer />
        <FlipBookDialog />
      </div>
    )
  }

  return (
    <div className="min-h-screen">
      {/* Skip-Link für Tastaturnutzer */}
      <a
        href="#buecher"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[80] focus:rounded-full focus:bg-primary focus:px-5 focus:py-2.5 focus:font-bold focus:text-primary-foreground"
      >
        {t.a11y.skipToContent}
      </a>
      <Header />
      <main id="inhalt">
        <Shop />
        {!SITE.hiddenSections.includes('app') && <AppSection />}
        {!SITE.hiddenSections.includes('supportedWorks') && <SupportedWorks />}
        {!SITE.hiddenSections.includes('tryit') && <TryIt />}
        <Mascot />
        <div className="publisher-info store-width">
          {!SITE.hiddenSections.includes('kids') && SITE.kidsVideos.length > 0 &&
            <MoreInfo label={de ? 'Videos aus dem Familienalltag' : 'Family videos'}><Family /></MoreInfo>}
          {SITE.creatorPartnerEnabled ? <CreatorPartnerTeaser /> : null}
          <MoreInfo label={de ? 'Häufige Fragen' : 'Frequently asked questions'}><Faq /></MoreInfo>
          {SITE.contactFormUrl && <MoreInfo label={de ? 'Kontakt aufnehmen' : 'Get in touch'}><Contact /></MoreInfo>}
        </div>
      </main>
      <Footer />
      <FlipBookDialog />
      {typeof window !== 'undefined' && new URLSearchParams(window.location.search).has('zaehler-test') ? <CounterSelfTest /> : null}
    </div>
  )
}
