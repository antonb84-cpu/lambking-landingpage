import AmazonRating from '@/components/AmazonRating'
import type { CSSProperties } from 'react'
import { ArrowRight } from 'lucide-react'
import { BOOKS, SITE, type Book } from '@/data/books'
import { bookPath } from '@/data/bookLink'
import { localizedBook, typeLabelOf } from '@/data/bookView'
import { hasEdition } from '@/data/catalog'
import { useLang } from '@/data/lang'
import { applyShopFilter, shopHref } from '@/data/shop'
import { textsFor } from '@/data/texts'
import { splitTitle, volumeLabel } from '@/data/titles'

// Nach Weihnachten übernimmt der Fischfang die Titelfläche, ohne erneuten Build.
export default function Hero() {
  const lang = useLang()
  const de = lang === 'de'
  const books = BOOKS.filter(b => !b.comingSoon && hasEdition(b,lang))
  const get = (id: string) => books.find(b => b.id === id)
  const advent = new Date().getMonth() >= 10 && get('nacht-voller-freude') && get(de ? 'buntstift-08' : 'christmas-story-coloring-en')
  const story = get(advent ? 'nacht-voller-freude' : 'simons-boot') ?? books.find(b => b.category === 'geschichten')
  const color = get(advent ? (de ? 'buntstift-08' : 'christmas-story-coloring-en') : (de ? 'buntstift-09' : 'buntstift-02'))
    ?? books.find(b => b.category === 'malbuecher')
  const line = advent
    ? (de ? ['Weihnachten', 'in Bethlehem', 'Lest gemeinsam, wie Jesus geboren wurde, oder malt die Geschichte mit euren Lieblingsfarben aus.']
          : ['Christmas', 'in Bethlehem', 'Read the story of Jesus’ birth together or bring it to life with your favorite colors.'])
    : (de ? ['Mit Jesus', 'auf dem See', 'Was macht Simon, als Jesus ihn bittet, die Netze noch einmal auszuwerfen? Entdeckt die Geschichte gemeinsam.']
          : ['On the lake', 'with Jesus', 'What will Simon do when Jesus asks him to cast his nets again? Read together or choose a coloring adventure.'])
  const labels = de ? ['Zum Vorlesen','Zum Ausmalen'] : ['Read together','Start coloring']
  return <section id="top" className="store-hero">
    <div className="store-width seasonal">
      <div className="seasonal-text">
        <p className="store-kicker">{de ? 'Mit Kindern die Bibel entdecken' : 'Explore the Bible with children'}</p>
        <h1>{line[0]} <em>{line[1]}</em></h1>
        <p>{line[2]}</p>
      </div>
      <div className="seasonal-books">
        {[story,color].map((book,i) => book && <a key={book.id} href={bookPath(book)}>
          <img src={localizedBook(book,lang).cover} fetchPriority="high" alt={localizedBook(book,lang).title}/>
          <span>{labels[i]}</span>
        </a>)}
      </div>
      <div className="seasonal-actions">
        {[story,color].map((book,i) => book && <a key={book.id} className={i ? 'store-btn outline-btn' : 'store-btn'} href={bookPath(book)}>{labels[i]}</a>)}
      </div>
      {story && <div className="seasonal-rating"><AmazonRating book={localizedBook(story,lang)} compact named /></div>}
    </div>
  </section>
}

function ShelfBook({book}: {book: Book}) {
  const lang = useLang()
  const shown = localizedBook(book, lang)
  const {main,sub} = splitTitle(shown)
  const href = bookPath(book)
  return <article className="shelf-book">
    <img alt="" src={shown.cover} loading="lazy" />
    <div>
      <p className="store-kicker">{[book.category === 'geschichten' ? (lang === 'de' ? 'Bilderbuch' : 'Picture book') : typeLabelOf(book,lang), volumeLabel(shown)].filter(Boolean).join(' · ')}</p>
      <h3><a href={href}>{main}</a></h3>
      {sub && <p>{sub}</p>}
      <span className="store-link">{lang === 'de' ? 'Zum Buch' : 'View book'}</span>
    </div>
  </article>
}

export function Highlights() {
  const lang = useLang()
  const de = lang === 'de'
  const available = BOOKS.filter(b => hasEdition(b,lang) && !b.comingSoon)
  const newest = available.filter(b => b.releaseDate).sort((a,b) => b.releaseDate!.localeCompare(a.releaseDate!))[0]
  const ids = [...new Set([newest?.id,'buntstift-02',de ? 'zachaeus' : 'the-man-in-the-tree', ...available.map(b => b.id)])]
  const picks = ids.map(id => available.find(b => b.id === id)).filter((b): b is Book => !!b).slice(0,3)
  return <div className="store-width highlight-shelf">
    <div className="shelf-heading">
      <h2>{de ? 'Entdecke unser Programm' : 'Explore our books'}</h2>
      <a className="store-link" href={shopHref()} onClick={e => {
        if (e.metaKey || e.ctrlKey || e.shiftKey) return
        e.preventDefault()
        applyShopFilter({category:'',query:''})
      }}>{de ? 'Alle Bücher ansehen' : 'See all books'} <ArrowRight size={16}/></a>
    </div>
    <div className="shelf-books">{picks.map(b => <ShelfBook key={b.id} book={b}/>)}</div>
  </div>
}

export function Collections() {
  const lang = useLang()
  const de = lang === 'de'
  const series = BOOKS.filter(b => b.id.startsWith('buntstift-') && hasEdition(b,lang) && !b.comingSoon)
    .sort((a,b) => a.id.localeCompare(b.id))
  const tags = de ? ['Weihnachten', 'Ostern', 'Jesus', 'Vorlesen', 'Ausmalen'] : ['Christmas','Easter','Jesus','Read aloud','Coloring']
  return <>
    <section id="reihen" className="store-series">
      <div className="store-width series-wrap">
        <div>
          <p className="store-kicker">{de ? 'Unsere Buchreihen' : 'Our book series'}</p>
          <h2>{de ? 'Mit Buntstift durch die Bibel' : 'Coloring Through the Bible'}</h2>
          <p>{de ? 'Von der Schöpfung bis zur Auferstehung. Links lest ihr die Geschichte, rechts könnt ihr das passende Bild ausmalen.' : 'Read a Bible story on the left and color the matching picture on the right.'}</p>
          <a className="store-btn outline-btn" href={shopHref({category:'malbuecher',query:de?'Mit Buntstift durch die Bibel':'Coloring Through the Bible'})}>
            {de ? 'Alle ' + series.length + ' Bände' : 'All ' + series.length + ' volumes'} <ArrowRight size={16}/></a>
        </div>
        <div className="series-books">
          {series.slice(0,3).map(b => <a key={b.id} href={bookPath(b)}><img alt={localizedBook(b,lang).title} src={localizedBook(b,lang).cover} loading="lazy"/></a>)}
        </div>
      </div>
    </section>
    <section id="themen" className="store-width store-topics">
      <h2>{de ? 'Themen entdecken' : 'Explore by topic'}</h2>
      <div>{tags.map(tag => <a key={tag} href={shopHref({query:tag})}>{tag} <ArrowRight size={16}/></a>)}</div>
    </section>
  </>
}

// Der redaktionell gewählte Bildausschnitt bleibt im App-Bereich erhalten.
export function LambyIllustration() {
  const t = textsFor(useLang())
  const h = SITE.hero
  const style = {
    '--hero-pos-m': h.focusMobile.x + '% ' + h.focusMobile.y + '%',
    '--hero-pos-d': h.focusDesktop.x + '% ' + h.focusDesktop.y + '%',
  } as CSSProperties
  return <picture className="lamby-scene">
    <source media="(min-width: 768px)" srcSet="images/hero-titel.webp" />
    <img src="images/hero-titel-mobil.webp" alt={t.hero.videoAlt} loading="lazy" style={style} />
  </picture>
}
