import { useState } from 'react'
import { Star } from 'lucide-react'
import { isMiddleClick, trackAmazonClick } from '@/data/analytics'
import type { RatedBook as Book } from '@/data/bookView'
import { SITE } from '@/data/books'
import { splitTitle } from '@/data/titles'
import { useLang } from '@/data/lang'

// Zuordnung nur zur belegten Ausgabe. Bei fehlendem oder veraltetem
// Datenstand führt der Link zur aktuellen Übersicht statt zu leeren Sternen.
export default function AmazonRating({book, compact=false, named=false}: {book: Book; compact?: boolean; named?: boolean}) {
  const de = useLang() === 'de'
  const [now] = useState(Date.now)
  if (!SITE.showRatings || !book.amazon.startsWith('https://')) return null
  const rating = book.amazonRating
  const count = book.amazonRatingCount
  const checked = book.amazonRatingChecked
  const locale = de ? 'de-DE' : 'en-US'
  const fresh = checked && now > Date.parse(checked) - 86400000 && now <= Date.parse(checked) + 30 * 86400000
  const display = !!rating && rating > 0 && rating <= 5 && !!count && count > 0 && fresh && !book.amazon.includes('tag=')
  if (compact && !display) return null
  const link = book.amazon.split('#')[0] + '#customerReviews'
  return <a href={link} className="rating-link" target="_blank" rel="noopener noreferrer"
    onClick={() => trackAmazonClick(book.id, book.lang)}
    onAuxClick={e => isMiddleClick(e) && trackAmazonClick(book.id, book.lang)}>
    {display ? <>
      {named && <span>{splitTitle(book).main}</span>}
      <span className="inline-flex items-center gap-1">
        <Star size={15} fill="#b77916" color="#885715" aria-hidden/>
        <strong>{rating.toLocaleString(locale,{minimumFractionDigits:1,maximumFractionDigits:1})} / 5</strong>
      </span>
      <span>{count} {de ? count === 1 ? 'Bewertung' : 'Bewertungen' : count === 1 ? 'rating' : 'ratings'} {de ? 'bei' : 'on'} Amazon</span>
      {!compact && <small>{de ? 'Stand' : 'As of'} {new Date(checked + 'T12:00:00').toLocaleDateString(locale)}</small>}
    </> : (de ? 'Bewertungen bei Amazon ansehen' : 'View ratings on Amazon')}
  </a>
}
