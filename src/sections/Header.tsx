import { useEffect, useRef, useState } from 'react'
import { ExternalLink, Menu, Search, X } from 'lucide-react'
import { setLang, useLang, type Lang } from '@/data/lang'
import { textsFor } from '@/data/texts'
import { openLegal } from '@/data/openLegal'
import { creatorPartnerHref, homeHref } from '@/data/routes'
import { BOOKS, CATEGORIES, SITE } from '@/data/books'
import { catLabelOf } from '@/data/bookView'
import { editionsOf } from '@/data/editions'
import { SHOP_FILTER_EVENT, applyShopFilter, initialShopFilter, isHomePage, shopHref, shopTexts, type ShopFilter } from '@/data/shop'
import type { FormEvent, MouseEvent } from 'react'

function SearchForm() {
  const lang = useLang()
  const s = shopTexts(lang)
  const [query, setQuery] = useState(() => initialShopFilter().query ?? '')
  const id = 'shop-search'

  // Der Bücherbereich kann die Suche leeren („Filter zurücksetzen“): das Feld zieht mit
  useEffect(() => {
    const onFilter = (event: Event) => {
      const detail = (event as CustomEvent<ShopFilter>).detail
      if (detail.query !== undefined) setQuery(detail.query)
    }
    window.addEventListener(SHOP_FILTER_EVENT, onFilter)
    return () => window.removeEventListener(SHOP_FILTER_EVENT, onFilter)
  }, [])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (isHomePage()) applyShopFilter({ query, category: '' })
    else window.location.assign(shopHref({ query }))
  }

  return (
    <form role="search" onSubmit={submit} className="store-search relative">
      <label className="sr-only" htmlFor={id}>{s.searchLabel}</label>
      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
      <input
        id={id}
        type="search"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          if (isHomePage()) applyShopFilter({ query: event.target.value, category: '' })
        }}
        placeholder={lang === 'de' ? 'Titel, Thema oder Figur' : 'Title, topic or character'}
        className="h-11 w-full rounded-md border border-border bg-[#faf8f3] pl-10 pr-4 text-sm font-semibold text-foreground placeholder:font-medium placeholder:text-muted-foreground focus-visible:border-primary focus-visible:outline-none"
      />
    </form>
  )
}

export default function Header() {
  const lang = useLang()
  const t = textsFor(lang)
  const [menuOpen, setMenuOpen] = useState(false)
  const menuBtnRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLElement>(null)

  // Bucharten mit mindestens einem Buch in dieser Sprache
  const categories = CATEGORIES.filter((c) =>
    BOOKS.some((b) => b.category === c.id && (b.lang === lang || editionsOf(b).some((edition) => edition.language === lang))),
  )
  const de = lang === 'de'
  const mainLinks = [
    { label: t.nav.books, href: shopHref() },
    ...(!SITE.hiddenSections.includes('app') ? [{ label: de ? 'Lamby App' : 'Lamby app', href: homeHref('#app') }] : []),
    ...(!SITE.hiddenSections.includes('supportedWorks') ? [{ label: de ? 'Wen wir unterstützen' : 'Who we support', href: homeHref('#unterstuetzte-werke') }] : []),
    { label: de ? 'Verlag' : 'About us', href: homeHref('#ueber') },
    ...(SITE.contactFormUrl ? [{ label: de ? 'Kontakt' : 'Contact', href: homeHref('#kontakt') }] : []),
  ]
  const moreLinks = [
    { label: t.nav.faq, href: homeHref('#faq') },
    { label: t.nav.support, href: homeHref('#unterstuetzen') },
    ...(SITE.creatorPartnerEnabled ? [{ label: t.creatorPartner.navLabel, href: creatorPartnerHref() }] : []),
  ]
  const browse = (event: MouseEvent, category = '') => {
    setMenuOpen(false)
    if (isHomePage() && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      event.preventDefault()
      applyShopFilter({ category, query: '' })
    }
  }
  useEffect(() => {
    if (!menuOpen) return
    const close = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMenuOpen(false)
        menuBtnRef.current?.focus()
      }
    }
    menuRef.current?.querySelector('a')?.focus()
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [menuOpen])

  const nav = mainLinks.map(({ label, href }, i) => (
    <a key={href} href={href} onClick={i === 0 ? e => browse(e) : () => setMenuOpen(false)}>{label}</a>
  ))
  return (
    <>
    <aside className="sponsor-notice" aria-label={de ? 'Werbung' : 'Advertisement'}>
      <a href="https://www.reach-ministries.de/copy-of-reach-street" rel="sponsored noopener noreferrer" target="_blank">
        <span className="sponsor-credit"><small>{de ? 'Werbung' : 'Ad'}</small> {de ? 'Unser Sponsor' : 'Our sponsor'} <strong>REACH Kids</strong></span>
        <span className="sponsor-text">{de ? 'Beim Kinderfrühstück und im Bibelkreis in Trossingen lernen Kinder Jesus kennen.' : 'At kids’ breakfasts and Bible club in Trossingen, children get to know Jesus.'}</span>
        <span className="sponsor-more">{de ? 'Mehr erfahren' : 'Learn more'} <ExternalLink size={14} aria-hidden /></span>
      </a>
    </aside>
    <header className="store-header">
      <div className="store-width store-bar">
        <a href="./" className="wordmark" aria-label={t.a11y.brandHome}>
          <img src="images/lambking-stories-logo-v2-256.webp?v=3" width="56" height="56" alt="" />
          <span>LambKing Stories</span>
        </a>
        <nav className="store-nav" aria-label={t.a11y.mainNavigation}>{nav}</nav>
        <SearchForm />
        <div className="store-lang" role="group" aria-label={t.a11y.languageChooser}>
          {(['de', 'en'] as Lang[]).map(l => (
            <button type="button" key={l} onClick={() => setLang(l)} aria-label={l === 'de' ? 'Deutsch' : 'English'}
              aria-pressed={lang === l}>{l.toUpperCase()}</button>
          ))}
        </div>
        <button ref={menuBtnRef} type="button" className="store-menu-btn" aria-expanded={menuOpen}
          aria-controls="mobile-menu" aria-label={menuOpen ? t.a11y.closeMenu : t.a11y.openMenu}
          onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X /> : <Menu />}</button>
      </div>
      {menuOpen && <nav ref={menuRef} id="mobile-menu" aria-label={t.a11y.mobileNavigation}
        onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget) && event.relatedTarget !== menuBtnRef.current) setMenuOpen(false) }}>
        {nav}
        <hr />
        {categories.map(c => <a href={shopHref({category:c.id})} key={c.id} onClick={e => browse(e,c.id)}>{catLabelOf(c.id,lang)}</a>)}
        <hr />
        {moreLinks.map(link => <a key={link.href} href={link.href} onClick={() => setMenuOpen(false)}>{link.label}</a>)}
        {(['impressum','datenschutz'] as const).map(key => <button key={key} type="button"
          onClick={() => {setMenuOpen(false); openLegal(key)}}>{t.footer[key]}</button>)}
      </nav>}
    </header>
    </>
  )
}
