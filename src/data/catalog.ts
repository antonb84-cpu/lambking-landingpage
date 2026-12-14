import type { Book } from './books'
import type { Lang } from './lang'
import { catLabelOf, localizedBook } from './bookView'
import { editionsOf } from './editions'
import ebookLinks from './ebookLinks.json'

export function hasEdition(b: Book, lang: string) {
  return b.lang === lang || editionsOf(b).some(e => e.language === lang)
}
export function digitalEditions(b: Book, language: string) {
  const links: Record<string, Record<string, {store:string; url:string}[]>> = ebookLinks
  return b.comingSoon ? [] : links[b.id]?.[language] ?? []
}

// Preise des eigenen Verlagsprogramms je Ausgabe. Bei abgelaufenem Stand
// oder Händlerwechsel wird ausschließlich auf den Händler verwiesen.
const prices: Record<string, { eur: number; checked: string }> = {
  B0HT4VWJ2V: { eur: 11.99, checked: '2026-12-13' },
  B0H377TMWS: { eur: 2.99, checked: '2026-12-13' },
}
export function priceFor(url: string, lang: Lang) {
  const id = url.match(/^https:\/\/www\.amazon\.de\/dp\/([A-Z0-9]{10})$/)?.[1]
  const price = id && prices[id]
  if (!price || Date.now() > Date.parse(price.checked) + 30 * 86400000) return ''
  return price.eur.toLocaleString(lang === 'de' ? 'de-DE' : 'en-IE', { style: 'currency', currency: 'EUR' })
}

const christmas = ['nacht-voller-freude', 'buntstift-08', 'bibelgeschichten-zum-ausmalen-3', 'christmas-story-coloring-en']
const easter = ['buntstift-10', 'bibelgeschichten-zum-ausmalen-2', 'easter-jesus-is-alive-coloring-en']
const jesus = [...christmas, ...easter, 'simons-boot', 'buntstift-09', 'zachaeus', 'the-man-in-the-tree']
const topics = [
  { ids: christmas, tags: 'Advent Weihnachten Weihnachtsgeschichte Christmas Nativity Krippe Betlehem Bethlehem' },
  { ids: easter, tags: 'Ostern Ostergeschichte Auferstehung Easter resurrection' },
  { ids: jesus, tags: 'Jesus' },
  { ids: ['simons-boot', 'buntstift-09'], tags: 'Simon Petrus Peter Fischfang' },
  { ids: ['zachaeus', 'the-man-in-the-tree'], tags: 'Zachäus Zacchaeus' },
]
export function relatedScore(book: Book, other: Book) {
  const shared = topics.filter(t => t.ids.includes(book.id) && t.ids.includes(other.id))
  const series = book.series?.split('·')[0].trim()
  return shared.reduce((n, t) => n + (t.ids === jesus ? 1 : 8), 0)
    + (series && series === other.series?.split('·')[0].trim() ? 3 : 0)
    + Number(book.category === other.category)
}
function normalize(value: string) {
  return value.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, ' ').trim()
}

export const seriesNames = {
  pictures: { de: 'LambKing Bilderbücher', en: 'LambKing Picture Books' },
  pencils: { de: 'Mit Buntstift durch die Bibel', en: 'Coloring Through the Bible' },
  holidays: { de: 'Bibelgeschichten zum Ausmalen', en: 'Bible Stories to Color' },
}

export function seriesName(book: Book) {
  return book.series?.split('·')[0].trim()
}

export function matchesBook(book: Book, lang: Lang, query: string) {
  const shown = localizedBook(book, lang)
  // Ein Reihenlink bleibt auch nach dem Sprachwechsel eindeutig.
  const search = normalize(query)
  const series = Object.values(seriesNames).find(s => normalize(s.de) === search || normalize(s.en) === search)
  if (series) return seriesName(shown) === series[lang]
  const types: Record<string,string> = {
    malbuecher: 'Malbuch Malbücher Ausmalbuch Ausmalbücher ausmalen coloring colouring',
    geschichten: 'Bilderbuch Bilderbücher Vorlesen Vorlesebuch Kinderbuch picture books read aloud',
    geschichtsbuecher: 'Sachbuch Sachbücher Wissen Geschichte history',
  }
  const digital = digitalEditions(book, lang)
  const words = [shown.title, shown.series, shown.description, shown.age, shown.detail,
    catLabelOf(book.category, lang), types[book.category], ...shown.highlights,
    ...topics.filter(t => t.ids.includes(book.id)).map(t => t.tags),
    ...digital.map(e => e.store), digital.length ? 'ebook E-Book digital' : '',
    shown.amazon && !book.comingSoon ? 'Taschenbuch print paperback' : '',
  ]
  const haystack = normalize(words.join(' '))
  return search.split(' ').every(word => haystack.includes(word))
}
