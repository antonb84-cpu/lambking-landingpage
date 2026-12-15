import type { CSSProperties } from 'react'
import type { Book } from '@/data/books'
import { coverFor } from '@/data/covers'
import { flipTotalFor } from '@/data/flipbooks'

// Estimate the paper block only. KDP white paper 0.0572 mm/page,
// premium colour 0.0596 mm/page. A digital-only edition stays flat.
export function Paperback({book,alt='',priority=false,lazy=false}: {
  book:Book; alt?:string; priority?:boolean; lazy?:boolean
}) {
  const {src,spread} = coverFor(book)
  const square = book.category === 'geschichten'
  const ratio = square ? 1 : book.category === 'geschichtsbuecher' ? .75 : 8.5/11
  const printed = !!book.amazon && !book.comingSoon && !/^(?:Kindle |Illustrated )?e-?book$/i.test(book.detail || '')
  const pages = Number(book.detail?.match(/(\d+)\s*(Seiten|pages)/i)?.[1]) ||
    flipTotalFor(book.id,book.lang) || (book.id === 'simons-boot' ? 36 : 0)
  const mm = printed ? Math.ceil(pages/2)*2 * (square ? .0596 : .0572) : 0
  const style = {
    '--ratio':ratio,
    '--edge': (mm / (8.5 * 25.4) * 100).toFixed(3) + '%',
  } as CSSProperties
  return <span className={'paperback' + (mm ? ' print-copy' : '')} style={style}>
    <span className={'paper-front' + (spread ? ' paper-spread' : '')}>
      <img src={src} alt={alt} loading={lazy ? 'lazy' : undefined}
        fetchPriority={priority ? 'high' : undefined} decoding="async" draggable="false" />
    </span>
  </span>
}
