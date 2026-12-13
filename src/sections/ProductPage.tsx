import { useState } from 'react'
import { ArrowLeft, ArrowRight, BookOpen, ExternalLink, PackageCheck } from 'lucide-react'
import AmazonRating from '@/components/AmazonRating'
import FlipBook from '@/components/FlipBook'
import ProductCard from '@/components/ProductCard'
import RichText from '@/components/RichText'
import { BookMediaGallery, BulkDiscountDialog, Lightbox } from '@/sections/Books'
import { BOOKS, SITE, type Book } from '@/data/books'
import { booksCopyForEdition, catLabelOf, localizedBook, typeLabelOf } from '@/data/bookView'
import { digitalEditions, hasEdition, relatedScore, priceFor } from '@/data/catalog'
import { editionsOf } from '@/data/editions'
import { flipLanguagesFor } from '@/data/flipbooks'
import { useLang } from '@/data/lang'
import { bookPath } from '@/data/bookLink'
import { openFlipBookById } from '@/data/openBook'
import { lastShopFilter, shopHref, shopTexts, siteRoot } from '@/data/shop'
import { textsFor } from '@/data/texts'
import { splitTitle } from '@/data/titles'
import { trackAmazonClick, isMiddleClick } from '@/data/analytics'

export default function ProductPage({ book }: { book: Book }) {
  const lang = useLang()
  const de = lang === 'de'
  const s = shopTexts(lang)
  const siteCopy = textsFor(lang).books
  const editions = editionsOf(book)
  const [picked, setPicked] = useState<{lang:string; edition:string} | null>(null)
  const [format,setFormat] = useState('')
  const [bulkOpen,setBulkOpen] = useState(false)
  const [zoom,setZoom] = useState<string|null>(null)
  const selected = picked?.lang === lang ? picked.edition : lang
  const edition = editions.find(e => e.language === selected) ?? editions.find(e => e.language === book.lang) ?? editions[0]
  const language = edition?.language ?? book.lang
  const shown = localizedBook(book,language)
  const copy = booksCopyForEdition(lang,language)
  const {main, sub} = splitTitle(shown)
  const canBuy = !book.comingSoon && !!edition?.amazon.startsWith('https://')
  const ebooks = digitalEditions(book,language)
  const formats = [
    ...(canBuy ? [{store:'print', url:edition.amazon, label:de ? 'Taschenbuch' : 'Paperback'}] : []),
    ...ebooks.map(e => ({...e, label:e.store === 'kindle' ? 'Kindle' : (de ? 'Google Play Bücher' : 'Google Play Books')})),
  ]
  const offer = formats.find(o => o.store === format) ?? formats[0]
  const print = offer?.store === 'print'
  const isAmazon = print || offer?.store === 'kindle'
  const action = print ? (de ? 'Taschenbuch bei Amazon kaufen' : 'Buy paperback on Amazon')
    : isAmazon ? (de ? 'Kindle-Ausgabe bei Amazon' : 'Kindle edition on Amazon') : (de ? 'E-Book bei Google Play' : 'E-book on Google Play')
  const canFlip = flipLanguagesFor(book.id).includes(language)
  const hasSample = canFlip || !!shown.samples.length
  const sample = (code = language) => {
    if (canFlip) openFlipBookById(book.id,code)
    else setZoom(shown.samples[0])
  }
  const scrollToFlip = () => document.getElementById('blick-ins-buch')?.scrollIntoView({block:'start'})
  const related = BOOKS.filter(b => b.id !== book.id && !b.comingSoon && hasEdition(b,lang))
    .sort((a,b) => relatedScore(book,b) - relatedScore(book,a)).slice(0,4)
  const next = book.id.startsWith('buntstift-') && BOOKS.find(b => b.id === 'buntstift-' + String(Number(book.id.slice(-2))+1).padStart(2,'0') && hasEdition(b,lang))
  const track = () => {
    if (print) trackAmazonClick(book.id,language)
    else if (offer.store === 'kindle') trackAmazonClick(book.id + '-kindle', language)
  }
  const buy = offer && <a className="store-btn purchase" href={offer.url} target="_blank" rel="noopener noreferrer"
    onClick={track} onAuxClick={e => isMiddleClick(e) && track()}>{action} <ExternalLink size={16} aria-hidden /></a>
  const christmas = book.id === 'nacht-voller-freude'
  const preview = de ? 'Leseprobe ansehen' : 'Read sample'
  return <main id="inhalt" className={'product-page' + (offer ? ' with-offer' : '')}>
    <div className="store-width">
      <nav className="store-crumbs" aria-label="Breadcrumb">
        <a href={shopHref(lastShopFilter())}><ArrowLeft size={16}/>{s.backAll}</a>
        <span aria-hidden>/</span><a href={siteRoot()}>{s.home}</a>
        <span aria-hidden>/</span><a href={shopHref({category:book.category})}>{catLabelOf(book.category,lang)}</a>
        <span aria-hidden>/</span><span aria-current="page">{main}</span>
      </nav>
      <div className="product-layout">
        <div className="store-media">
          <BookMediaGallery key={book.id+language} book={canFlip ? {...shown,samples:[]} : shown} onZoom={setZoom} copy={copy} page
            onCoverClick={canFlip ? scrollToFlip : hasSample ? () => sample() : undefined}
            coverClickLabel={canFlip ? siteCopy.flipInside : preview} />
        </div>
        <div className="product-copy">
          <p className="store-kicker" lang={language}>{shown.series || typeLabelOf(book,lang)}</p>
          <h1 lang={language}>{main}</h1>
          {sub && <p className="product-sub" lang={language}>{sub}</p>}
          <p className="book-facts">{[SITE.authorName,shown.age,shown.detail,christmas && language === 'de' && '21,59 × 21,59 cm'].filter(Boolean).join(' · ')}</p>
          <p className="product-description" lang={language}><RichText text={shown.description} /></p>
          <div className="product-sample">
            {hasSample && <button className="store-btn outline-btn" type="button" onClick={() => sample()}><BookOpen size={18}/>{preview}</button>}
            {canBuy && <AmazonRating book={shown} />}
          </div>
          {editions.length > 1 && <div className="edition-row" role="group" aria-label={s.editionLabel}>
            <span>{s.editionLabel}</span>
            {editions.map(e => <button key={e.language} type="button" aria-pressed={e.language === language}
              onClick={() => {setPicked({lang,edition:e.language});setFormat('');setZoom(null)}}>
              {e.language === 'de' ? 'Deutsch' : e.language === 'en' ? 'English' : e.language.toUpperCase()}
            </button>)}
          </div>}
          {offer ? <>
            <div className="format-row" role="group" aria-label={de ? 'Ausgabe' : 'Format'}>
              {formats.map(item => <button type="button" key={item.store} aria-pressed={offer.store === item.store}
                onClick={() => setFormat(item.store)}>{item.label} <strong>{priceFor(item.url,lang)}</strong></button>)}
            </div>
            {buy}
            {print && <button type="button" className="bulk-link" onClick={() => setBulkOpen(true)}>
              <PackageCheck size={18} aria-hidden />{siteCopy.bulkDiscountButton}
            </button>}
            <p className="book-facts">{print ? s.soldVia : de ? 'Digitaler Download beim gewählten Anbieter' : 'Digital download from the selected retailer'}
              {priceFor(offer.url,lang) ? (de ? ' · Preisstand 13.12.2026' : ' · Price checked Dec 13, 2026') : null}</p>
          </> : <p className="mt-4 font-bold">{book.comingSoon ? copy.comingSoonText : copy.amazonPending}</p>}
          <div className="product-notes" lang={language}>
            <h2>{copy.bookInfoTitle}</h2>
            <ul>{shown.highlights.map(h => <li key={h}><RichText text={h}/></li>)}</ul>
            {christmas && <p>{language === 'de' ? 'Lukas 2,1–20 · Was würdest du die Hirten fragen, wenn sie dir von dieser Nacht erzählen?' : 'Luke 2:1–20 · What would you ask the shepherds about that night?'}</p>}
            {christmas && language === 'de' && <p>Taschenbuch · ISBN 979-8146520469 · 27. November 2026</p>}
            {next && <a className="store-link" href={bookPath(next)}>{de ? 'Nächster Band' : 'Next volume'} <ArrowRight size={16}/> {splitTitle(localizedBook(next,lang)).main}</a>}
          </div>
        </div>
      </div>
      {canFlip && <section id="blick-ins-buch" className="store-flip" aria-label={s.insideTitle}>
        <h2>{s.insideTitle}</h2><p>{s.insideHint}</p>
        <FlipBook key={book.id+language} book={book} initialLanguage={language} onFullscreen={sample}/>
      </section>}
      {related.length > 0 && <section className="product-related" aria-label={s.related}>
        <div className="shelf-heading"><h2>{s.related}</h2><a href={shopHref()} className="store-link">{s.backToBooks}</a></div>
        <ul className="mt-4 grid grid-cols-2 gap-4 md:grid-cols-4 md:gap-7">
          {related.map(b => <li key={b.id}><ProductCard book={b}/></li>)}
        </ul>
      </section>}
    </div>
    {offer && !zoom && !bulkOpen && <div className="mobile-order">{buy}</div>}
    {!canFlip && <Lightbox src={zoom} sources={shown.samples} onClose={() => setZoom(null)} onNavigate={setZoom}
      label={copy.backToBook} previousLabel={copy.previousPage} nextLabel={copy.nextPage} pageLabel={copy.page} imageAlt={shown.title+' – '+copy.enlargedSamplePage}/>}
    <BulkDiscountDialog open={bulkOpen} onOpenChange={setBulkOpen} bookTitle={shown.title}/>
  </main>
}
