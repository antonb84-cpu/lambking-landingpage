import { Paperback } from '@/components/Paperback'
import { ExternalLink } from 'lucide-react'
import { isNew, type Book } from '@/data/books'
import { bookPath } from '@/data/bookLink'
import { localizedBook, typeLabelOf } from '@/data/bookView'
import { digitalEditions, priceFor, seriesName } from '@/data/catalog'
import { useLang } from '@/data/lang'
import { shopTexts } from '@/data/shop'
import { textsFor } from '@/data/texts'
import { splitTitle, volumeLabel } from '@/data/titles'
import { trackAmazonClick, isMiddleClick } from '@/data/analytics'
import AmazonRating from './AmazonRating'

export default function ProductCard({book,inSeries = false}: {book: Book; inSeries?: boolean}) {
  const lang = useLang()
  const de = lang === 'de'
  const shown = localizedBook(book,lang)
  const {main, sub} = splitTitle(shown)
  const href = bookPath(book)
  const ebooks = digitalEditions(book,lang)
  const print = !book.comingSoon && shown.amazon.startsWith('https://')
  const retailer = print ? shown.amazon : ebooks[0]?.url
  const isAmazon = retailer?.includes('amazon.')
  const track = () => {
    if (print) trackAmazonClick(book.id,lang)
    else if (ebooks[0]?.store === 'kindle') trackAmazonClick(book.id + '-kindle',lang)
  }
  const type = book.category === 'geschichten' ? (de ? 'Bilderbuch' : 'Picture book') : typeLabelOf(book,lang)
  return <article className="catalog-card">
    <div className="catalog-cover">
      <Paperback book={shown} lazy />
    </div>
    <p className="store-kicker">{[inSeries && volumeLabel(shown) ? '' : book.category === 'malbuecher' ? seriesName(shown) || type : type,volumeLabel(shown)].filter(Boolean).join(' · ')}</p>
    <h3><a href={href}>{main}</a></h3>
    {sub && <p className="text-sm text-slate-600">{sub}</p>}
    <p className="text-[13px] text-slate-600">{[shown.age,shown.detail].filter(Boolean).join(' · ')}</p>
    {book.comingSoon ? <span className="text-sm font-bold">{textsFor(lang).books.comingSoonBadge}</span>
      : isNew(book) && <span className="absolute left-2 top-5 rounded bg-primary px-2 py-1 text-xs font-bold text-white">{de ? 'Neu' : 'New'}</span>}
    {print && <AmazonRating book={shown} compact />}
    <div className="mt-auto flex flex-wrap items-center gap-x-4">
      <span className="store-link">{shopTexts(lang).details}</span>
      {retailer && <a className="retailer" href={retailer} target="_blank" rel="noopener noreferrer" onClick={track}
        onAuxClick={e => isMiddleClick(e) && track()} aria-label={shown.title + ' – ' + (isAmazon ? 'Amazon' : 'Google Play')}>
        {priceFor(retailer,lang) || (isAmazon ? 'Amazon' : 'Google Play')} <ExternalLink size={14} aria-hidden />
      </a>}
    </div>
  </article>
}
