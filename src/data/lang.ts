// ─────────────────────────────────────────────────────────────
// Sprachsteuerung der Landingpage (Deutsch / English)
// Umschalten über den DE/EN-Schalter im Header oder ?lang=en
// in der Adresse. Die Auswahl bleibt im Browser gespeichert
// (localStorage, Schlüssel „lambking-lang" – siehe Datenschutz).
// ─────────────────────────────────────────────────────────────

import { useEffect, useState } from 'react'
import { isBookPath } from './bookLink'
import { isCreatorPartnerPath } from './routes'
import { SITE } from './books'

export type Lang = 'de' | 'en'

const META: Record<'home' | 'creatorPartner', Record<Lang, { title: string; description: string; canonical: string }>> = {
  home: {
    de: {
      title: 'LambKing Stories – Christliche Kinderbücher & Malbücher',
      description:
        'Entdeckt christliche Bilderbücher, Malbücher und E-Books für Kinder. Lest gemeinsam eine Leseprobe oder erlebt mit Lamby biblische Abenteuer.',
      canonical: 'https://lambking.store/',
    },
    en: {
      title: 'LambKing Stories – Christian Picture Books & Coloring Books',
      description:
        "Explore Christian picture books, coloring books and e-books for children. Read a sample together or experience Bible adventures with Lamby.",
      canonical: 'https://lambking.store/',
    },
  },
  creatorPartner: {
    de: {
      title: 'Creator- oder Influencer-Partner werden | LambKing Stories',
      description:
        'Bewirb dich als Creator- oder Influencer-Partner von LambKing Stories und empfehle biblische Kinderbücher authentisch an deine Community.',
      canonical: 'https://lambking.store/creator-partner/',
    },
    en: {
      title: 'Become a Creator or Influencer Partner | LambKing Stories',
      description:
        'Apply to become a LambKing Stories Creator or Influencer Partner and authentically share Bible-based children’s books with your community.',
      canonical: 'https://lambking.store/creator-partner/',
    },
  },
}

function initialLang(): Lang {
  if (typeof window === 'undefined') return 'de'
  const url = new URLSearchParams(window.location.search).get('lang')
  if (url === 'en' || url === 'de') {
    try { window.localStorage.setItem('lambking-lang', url) } catch { /* privates Fenster */ }
    return url
  }
  try { return window.localStorage.getItem('lambking-lang') === 'en' ? 'en' : 'de' } catch { return 'de' }
}

function applyDocumentMeta(l: Lang) {
  if (typeof document === 'undefined') return
  document.documentElement.lang = l
  if (isBookPath()) return // Buchseiten behalten ihren eigenen Titel, ihre Beschreibung und ihren Canonical aus dem Build
  const page = SITE.creatorPartnerEnabled && isCreatorPartnerPath() ? 'creatorPartner' : 'home'
  const meta = META[page][l]
  document.documentElement.lang = l
  document.title = meta.title
  document.querySelector('meta[name="description"]')?.setAttribute('content', meta.description)
  document.querySelector('link[rel="canonical"]')?.setAttribute('href', meta.canonical)
  document.querySelector('meta[property="og:title"]')?.setAttribute('content', meta.title)
  document.querySelector('meta[property="og:description"]')?.setAttribute('content', meta.description)
  document.querySelector('meta[property="og:url"]')?.setAttribute('content', meta.canonical)
  document.querySelector('meta[property="og:locale"]')?.setAttribute('content', l === 'de' ? 'de_DE' : 'en_US')
  document.querySelector('meta[name="twitter:title"]')?.setAttribute('content', meta.title)
  document.querySelector('meta[name="twitter:description"]')?.setAttribute('content', meta.description)
}

let current: Lang = initialLang()
const subs = new Set<() => void>()

export function setLang(l: Lang) {
  current = l
  if (typeof window !== 'undefined') {
    const url = new URL(window.location.href)
    url.searchParams.set('lang', l)
    history.replaceState(history.state, '', url)
    try { window.localStorage.setItem('lambking-lang', l) } catch { /* privates Fenster */ }
    applyDocumentMeta(l)
  }
  subs.forEach((f) => f())
}

// Beim ersten Laden html lang + Titel/Meta korrekt setzen
if (typeof window !== 'undefined') applyDocumentMeta(current)

/** Aktuelle Sprache in Komponenten verwenden */
export function useLang(): Lang {
  const [, force] = useState(0)
  useEffect(() => {
    const f = () => force((x) => x + 1)
    subs.add(f)
    return () => {
      subs.delete(f)
    }
  }, [])
  return current
}
