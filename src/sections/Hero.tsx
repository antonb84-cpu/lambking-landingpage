import { useState, useRef, useEffect, type ReactNode, type CSSProperties } from 'react'
import { ChevronLeft, ChevronRight, Pause, Play, ArrowRight, BookOpen, PencilLine, BookMarked } from 'lucide-react'
import { BOOKS, SITE, CATEGORIES } from '@/data/books'
import { bookPath } from '@/data/bookLink'
import { localizedBook, catLabelOf } from '@/data/bookView'
import { hasEdition, seriesName } from '@/data/catalog'
import { useLang } from '@/data/lang'
import { applyShopFilter, shopHref } from '@/data/shop'
import { splitTitle } from '@/data/titles'
import { textsFor } from '@/data/texts'

// Saisonale Auswahl und direkte Einstiege für Links aus Kampagnen.
function isAdvent() {
  return new Date().getMonth() >= 10 || new URLSearchParams(window.location.search).get('thema') === 'weihnachten'
}

function features(lang: 'de' | 'en') {
  const de = lang === 'de'
  const get = (id: string) => {
    const book = BOOKS.find(b => b.id === id && !b.comingSoon && hasEdition(b,lang))
    return book && localizedBook(book,lang)
  }
  const theme = new URLSearchParams(window.location.search).get('thema')
  const christmas = get('nacht-voller-freude')
  const coloring = get(de ? 'buntstift-08' : 'christmas-story-coloring-en')
  const simon = get('simons-boot')
  const slides: {id:string; label:string; line:string[]; content:ReactNode; actions:ReactNode}[] = []
  if (christmas && coloring && isAdvent()) {
    const pair = [christmas,coloring]
    const labels = de ? ['Zum Vorlesen','Zum Ausmalen'] : ['Read together','Start coloring']
    slides.push({
      id:'weihnachten', label:de ? 'Weihnachten' : 'Christmas',
      line:de ? ['Weihnachten', 'in Bethlehem', 'Warum liegt der Retter der Welt in einer Krippe? Entdeckt mit euren Kindern die Geschichte von Jesu Geburt.']
        : ['Christmas', 'in Bethlehem', 'Why is the Savior of the world lying in a manger? Discover the story of Jesus’ birth with your children.'],
      content:<div className="seasonal-books">
        {pair.map((book,i) => <a key={book.id} href={bookPath(book)}>
          <img src={book.cover} fetchPriority="high" alt={book.title}/>
          <span>{labels[i]}</span>
        </a>)}
      </div>,
      actions:pair.map((book,i) => <a key={book.id} className={i ? 'store-btn outline-btn' : 'store-btn'} href={bookPath(book)}>{labels[i]}</a>),
    })
  }
  if (simon) {
    const pages = simon.samples?.slice(0,2) ?? []
    slides.push({
      id:'simon', label:'Simon',
      line:de ? ['Der Gast', 'in Simons Boot', 'Die ganze Nacht blieben die Netze leer. Jetzt bittet Jesus Simon, noch einmal hinauszufahren. Wird Simon ihm vertrauen?']
        : ['The Guest', 'in Simon’s Boat', 'All night long the nets came up empty. Now Jesus asks Simon to go out again. Will he trust him?'],
      content:<a className="feature-art feature-spread" href={bookPath(simon)} aria-label={simon.title}>
        {(pages.length === 2 ? pages : [simon.cover]).map(src => <img key={src} src={src} alt="" draggable="false" />)}
      </a>,
      actions:<a className="store-btn" href={bookPath(simon)}><BookOpen size={19} aria-hidden/>{de ? 'Zum Bilderbuch' : 'Explore the book'}</a>,
    })
  }
  if (!SITE.hiddenSections.includes('app')) {
    slides.push({
      id:'lamby', label:'Lamby',
      line:de ? ['Bibelabenteuer', 'mit Lamby', 'Folgt Noah auf der Abenteuerkarte, sammelt Sterne und spielt zusammen eine Runde Bibel-Bingo.']
        : ['Bible adventures', 'with Lamby', 'Follow Noah on the adventure map, collect stars and play a round of Bible Bingo as a family.'],
      content:<a className="feature-art feature-phones" href="#app" aria-label={de ? 'Zur Lamby App' : 'Explore the Lamby app'}>
        <img src={de ? 'images/app/de-noah.webp' : 'images/app/en-noah.webp'} alt="" draggable="false"/>
        <img src={de ? 'images/app/de-bingo.webp' : 'images/app/en-bingo.webp'} alt="" draggable="false"/>
        <img src="images/lamm-freisteller.webp" alt="" draggable="false"/>
      </a>,
      actions:<a href="#app" className="store-btn">{de ? 'App entdecken' : 'Explore the app'}<ArrowRight size={18} aria-hidden/></a>,
    })
  }
  return {slides, start:Math.max(0,slides.findIndex(s=>s.id===theme))}
}

const motionQuery = '(prefers-reduced-motion: reduce)'
export default function Hero() {
  const lang = useLang()
  const de = lang === 'de'
  const {slides,start} = features(lang)
  const count = slides.length
  const root = useRef<HTMLElement>(null)
  const touch = useRef<{x:number;y:number} | null>(null)
  const [index,setIndex] = useState(start)
  const [paused,setPaused] = useState(() => matchMedia(motionQuery).matches)
  const [hover,setHover] = useState(false)
  const [visible,setVisible] = useState(false)
  const [direction,setDirection] = useState(1)
  const current = index < count ? index : 0
  useEffect(() => {
    const el = root.current
    if (!el) return
    const motion = matchMedia(motionQuery)
    const stopMotion = () => { if (motion.matches) setPaused(true) }
    let inView = false
    const update = () => setVisible(inView && !document.hidden)
    const observer = new IntersectionObserver(([entry]) => {
      inView = entry.intersectionRatio >= .4
      update()
    }, {threshold:.4})
    observer.observe(el)
    document.addEventListener('visibilitychange',update)
    motion.addEventListener('change',stopMotion)
    return () => {
      observer.disconnect()
      document.removeEventListener('visibilitychange',update)
      motion.removeEventListener('change',stopMotion)
    }
  },[])
  useEffect(() => {
    if (paused || hover || !visible || count < 2) return
    const timer = window.setTimeout(() => {
      setDirection(1)
      setIndex((current+1)%count)
    },8000)
    return () => window.clearTimeout(timer)
  },[current,paused,hover,visible,count])
  function move(step:number) {
    setPaused(true)
    setDirection(step < 0 ? -1 : 1)
    setIndex((current+step+count)%count)
  }
  if (!count) return null
  return <section ref={root} id="top" className="store-hero" data-theme={slides[current].id}
      aria-label={de ? 'Unsere Empfehlungen' : 'Featured highlights'} aria-roledescription={de ? 'Karussell' : 'Carousel'}
      onPointerEnter={e=>{ if(e.pointerType==='mouse') setHover(true) }}
      onPointerLeave={()=>setHover(false)}
      onFocus={e=>{ if(e.target.matches(':focus-visible')) setPaused(true) }}
      onKeyDown={e=>{
        if (count < 2 || !['ArrowRight','ArrowLeft'].includes(e.key)) return
        e.preventDefault()
        if (e.target instanceof Element && e.target.closest('.seasonal')) root.current?.querySelector<HTMLButtonElement>('.feature-controls [aria-current]')?.focus()
        move(e.key==='ArrowRight' ? 1 : -1)
      }}>
    <div className="feature-stage" data-direction={direction}
        onTouchStart={e=>{
          const p=e.touches[0]
          touch.current=e.touches.length===1 ? {x:p.clientX,y:p.clientY} : null
        }}
        onTouchCancel={()=>{touch.current=null}}
        onTouchEnd={e=>{
          const p=touch.current
          touch.current=null
          if (!p || count < 2) return
          const dx=e.changedTouches[0].clientX-p.x
          const dy=e.changedTouches[0].clientY-p.y
          if (Math.abs(dx)>48 && Math.abs(dx)>Math.abs(dy)*1.5) move(dx<0 ? 1 : -1)
        }}>
      {slides.map(({id,line,content,actions},i)=>{
        const active=i===current
        const Heading = active ? 'h1' : 'div'
        return <div key={id} className="store-width seasonal" inert={!active} aria-hidden={!active}>
          <div className="seasonal-text">
            <p className="store-kicker">{de ? 'Ein christliches Familienprojekt' : 'A Christian family project'}</p>
            <Heading className="feature-title">{line[0]} <em>{line[1]}</em></Heading>
            <p>{line[2]}</p>
          </div>
          {content}
          <div className="seasonal-actions">{actions}</div>
        </div>
      })}
    </div>
    {count>1 && <div className="feature-controls">
      <button type="button" aria-label={de?'Vorheriges Motiv':'Previous slide'} onClick={()=>move(-1)}><ChevronLeft size={20}/></button>
      {slides.map(({id,label},i)=><button type="button" key={id} className="feature-choice" aria-current={i===current ? 'true' : undefined}
          onClick={()=>move(i-current)}>{label}</button>)}
      <button type="button" aria-label={de?'Nächstes Motiv':'Next slide'} onClick={()=>move(1)}><ChevronRight size={20}/></button>
      <button type="button" className="feature-toggle" aria-label={paused ? (de?'Automatischen Wechsel starten':'Start rotation') : (de?'Automatischen Wechsel pausieren':'Pause rotation')}
          onClick={()=>{setHover(false);setPaused(!paused)}}>{paused ? <Play size={16}/> : <Pause size={16}/>}</button>
      <span className="sr-only" aria-live={paused?'polite':'off'}>{slides[current].line.slice(0,2).join(' ')}</span>
    </div>}
  </section>
}

// Die Auswahl bleibt beim Wechsel der Motive stabil.
const picks = [
  { id: 'simons-boot', de: 'Wird Simon die leeren Netze auf Jesu Wort hin noch einmal auswerfen?', en: 'Will Simon cast his empty nets again when Jesus asks him to?' },
  { id: 'nacht-voller-freude', de: 'Was hören die Hirten in dieser Nacht auf den Feldern bei Bethlehem?', en: 'What do the shepherds hear in the fields near Bethlehem that night?' },
  { id: 'buntstift-02', de: 'Begleitet Noah in die Arche und malt den Regenbogen, den Gott ihm zeigt.', en: 'Join Noah on the ark and color the rainbow God shows him.' },
  { id: 'zachaeus', englishId: 'the-man-in-the-tree', de: 'Zachäus will Jesus nur von Weitem sehen. Da ruft Jesus ihn beim Namen.', en: 'Zacchaeus just wants to see Jesus from afar. Then Jesus calls his name.' },
  { id: 'buntstift-06', de: 'Warum traut sich der junge Hirte David, dem Riesen Goliath entgegenzutreten?', en: 'Why does David, a young shepherd, dare to face Goliath?' },
  { id: 'buntstift-04', de: 'Josef ist weit weg von zu Hause. Doch Gott lässt ihn nicht allein.', en: 'Joseph is far from home, but God is still with him.' },
]

// Pro lieferbarer Buchart ein Einstieg. Weitere Bände und Reihen bleiben im Katalog.
export function Collections() {
  const lang = useLang()
  const de = lang === 'de'
  const available = BOOKS.filter(b => !b.comingSoon && hasEdition(b,lang)).map(b => localizedBook(b,lang))
  const advent = isAdvent() && available.some(b => b.id === (de ? 'buntstift-08' : 'christmas-story-coloring-en'))
  const selection = picks.flatMap(pick => {
    const id = de ? pick.id : pick.englishId ?? pick.id
    const book = available.find(item => item.id === id)
    return book && !(advent && id === 'nacht-voller-freude') ? [{book, teaser: pick[lang]}] : []
  }).slice(0,4)
  const categories = CATEGORIES.map(({id}) => {
    const books = available.filter(book => book.category === id)
    const series = [...new Set(books.map(seriesName).filter((name): name is string => !!name))]
    return { id, series, count: books.length }
  }).filter(c => c.count > 0)

  return <div className="store-width category-overview">
    <div className="shelf-heading">
      <h2>{de ? 'Bücher entdecken' : 'Explore our books'}</h2>
      <a className="store-link" href={shopHref()} onClick={e => {
        if (e.metaKey || e.ctrlKey || e.shiftKey) return
        e.preventDefault()
        applyShopFilter({category:'',query:''})
      }}>{de ? 'Alle Bücher' : 'All books'} <ArrowRight size={17} aria-hidden/></a>
    </div>
    <ul className="reading-list">
      {selection.map(({book,teaser}) => {
        const {main} = splitTitle(book)
        const title = de ? main : main.split(': ')[0]
        const type = book.category === 'geschichten' ? (de ? 'Bilderbuch' : 'Picture book') : (de ? 'Malbuch' : 'Coloring book')
        return <li key={book.id}>
          <a className="reading-pick" href={bookPath(book)}>
            <div className="pick-cover"><img src={book.cover} alt="" decoding="async" /></div>
            <span className="store-kicker">{type}</span>
            <h3>{title}<ArrowRight aria-hidden size={17}/></h3>
            <p>{teaser}</p>
          </a>
        </li>
      })}
    </ul>
    <div id="reihen" className="category-grid">
      {categories.map(({id,series,count}) => {
        const label = catLabelOf(id,lang)
        const Icon = id === 'geschichten' ? BookOpen : id === 'malbuecher' ? PencilLine : BookMarked
        return <article className="category-entry" data-category={id} key={id}>
          <Icon size={24} strokeWidth={1.7} aria-hidden />
          <div>
            <h3><a href={shopHref({category:id})}>{label} <ArrowRight aria-hidden size={22}/></a></h3>
            <div className="category-series">
              {series.slice(0,2).map(name => <a key={name} href={shopHref({category:id,series:name})}>{name}</a>)}
              {(!series.length || series.length > 2) && <a href={shopHref({category:id})}>
                {de ? 'Alle Titel ansehen' : 'Browse all titles'} ({count})
              </a>}
            </div>
          </div>
        </article>
      })}
    </div>
  </div>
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
