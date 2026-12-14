import { useState } from 'react'
import { ChevronLeft, ChevronRight, ZoomIn } from 'lucide-react'
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { LambyIllustration } from './Hero'
import RichText from '@/components/RichText'
import StoreBadges from '@/components/StoreBadges'
import { SITE } from '@/data/books'
import { useLang } from '@/data/lang'
import { textsFor } from '@/data/texts'

const englishImages: Record<string,string> = {
  'images/app/de-jesus.webp': 'images/app/en-jesus.webp',
  'images/app/de-noah.webp': 'images/app/en-noah.webp',
  'images/app/de-bingo.webp': 'images/app/en-bingo.webp',
  'images/app/de-malen.webp': 'images/app/en-malen.webp',
}

function AppGallery() {
  const lang = useLang()
  const de = lang === 'de'
  const [index, setIndex] = useState(0)
  const screens = SITE.appScreens
  const imageFor = (src: string) => de ? src : englishImages[src] ?? src
  const current = screens[index]
  const move = (step: number) => setIndex(i => (i + step + screens.length) % screens.length)
  if (!current) return null
  return <Dialog>
      <DialogTrigger className="app-thumbnail" onClick={() => setIndex(0)}>
        <LambyIllustration />
        <img src={imageFor(screens[0].src)} loading="lazy" decoding="async" alt=""/>
        <span><ZoomIn size={17} aria-hidden/> {de ? 'App-Bilder ansehen' : 'View screenshots'} ({screens.length})</span>
      </DialogTrigger>
      <DialogContent className="app-zoom" onKeyDown={e => {
        if (e.key === 'ArrowLeft') move(-1)
        if (e.key === 'ArrowRight') move(1)
      }}>
        <DialogTitle aria-live="polite">{current[lang].title} · {index + 1} / {screens.length}</DialogTitle>
        <div>
          <button type="button" aria-label={de ? 'Vorheriges Bild' : 'Previous image'} onClick={() => move(-1)}><ChevronLeft/></button>
          <img src={imageFor(current.src)} alt={current[lang].title}/>
          <button type="button" aria-label={de ? 'Nächstes Bild' : 'Next image'} onClick={() => move(1)}><ChevronRight/></button>
        </div>
        <DialogDescription>{current[lang].text}</DialogDescription>
      </DialogContent>
  </Dialog>
}

export default function AppSection() {
  const lang = useLang()
  const t = textsFor(lang)
  return <section id="app" className="lamby-app">
    <div className="store-width app-layout">
      <AppGallery />
      <div className="app-copy">
        <p className="store-kicker">{lang === 'de' ? 'Mit Lamby auf Entdeckungsreise' : 'Explore with Lamby'}</p>
        <h2>{t.app.title}</h2>
        <p className="app-lead"><RichText text={t.app.text} /></p>
        <p className="text-sm leading-relaxed">{lang === 'de'
          ? 'Lesen und erste Abenteuer sind kostenlos. Lamby Plus bietet außerdem Hörgeschichten, Malbücher und Familienspiele wie Bibel-Bingo.'
          : 'Read stories and try the first adventures for free. Lamby Plus adds all adventures, audio stories, coloring books and family games like Bible Bingo.'}</p>
        <StoreBadges onlyLinks className="mt-5" />
      </div>
    </div>
  </section>
}
