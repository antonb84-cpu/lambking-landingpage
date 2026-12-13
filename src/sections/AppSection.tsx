import { LambyIllustration } from './Hero'
import RichText from '@/components/RichText'
import StoreBadges from '@/components/StoreBadges'
import { useLang } from '@/data/lang'
import { textsFor } from '@/data/texts'

export default function AppSection() {
  const lang = useLang()
  const t = textsFor(lang)
  return <section id="app" className="lamby-app">
    <div className="store-width app-layout">
      <LambyIllustration />
      <div className="app-copy">
        <p className="store-kicker">{t.app.eyebrow}</p>
        <h2>{t.app.title}</h2>
        <p className="app-lead"><RichText text={t.app.text} /></p>
        <p className="text-sm leading-relaxed">{lang === 'de'
          ? 'Geschichten selbst lesen und die ersten Abenteuer ausprobieren ist kostenlos. Mit Lamby Plus kommen alle Abenteuer, Hörgeschichten, Malbücher und Familienspiele wie Bibel-Bingo dazu.'
          : 'Read stories and try the first adventures for free. Lamby Plus adds all adventures, audio stories, coloring books and family games like Bible Bingo.'}</p>
        <StoreBadges onlyLinks className="mt-5" />
      </div>
    </div>
  </section>
}
