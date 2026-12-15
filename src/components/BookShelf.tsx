import { useEffect, useRef, useState } from 'react'
import { ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react'
import { SITE, type Book } from '@/data/books'
import { useLang } from '@/data/lang'
import { isLocalPreview } from '@/data/analytics'
import { bookPath } from '@/data/bookLink'
import { applyShopFilter, shopHref } from '@/data/shop'
import { splitTitle } from '@/data/titles'
import { typeLabelOf } from '@/data/bookView'
import { Paperback } from './Paperback'

// The preview uses a labelled example. Never expose private statistics or tokens.
export function BookShelf({books,teasers}: {books:Book[];teasers:Map<string,string>}) {
  const lang = useLang()
  const de = lang === 'de'
  const rail = useRef<HTMLUListElement>(null)
  const [results,setResults] = useState<{lang:string; ids:string[]}>()
  const [edges,setEdges] = useState({start:true,end:false})
  const example = import.meta.env.VITE_SHELF_SAMPLE === 'yes' && isLocalPreview()
  useEffect(()=>{
    if (isLocalPreview() || !SITE.analyticsUrl) return
    const controller = new AbortController()
    const timeout = setTimeout(()=>controller.abort(),3000)
    fetch(SITE.analyticsUrl.replace(/\/+$/,'')+'/popular?lang='+lang,{
      credentials:'omit',referrerPolicy:'no-referrer',signal:controller.signal,
    }).then(r => r.ok ? r.json() : null).then(data=>{
      if (!controller.signal.aborted && Array.isArray(data?.ids) && !rail.current?.scrollLeft && !rail.current?.contains(document.activeElement))
        setResults({lang,ids:data.ids})
    }).catch(()=>{}).finally(()=>clearTimeout(timeout))
    return ()=>{clearTimeout(timeout);controller.abort()}
  },[lang])
  const ranked = results?.lang===lang ? books.filter(b=>results.ids.includes(b.id))
    .sort((a,b)=>results.ids.indexOf(a.id)-results.ids.indexOf(b.id)) : []
  const popular = ranked.length >= 5
  const titles = popular ? ranked.slice(0,10) : books.slice(0,10)
  const check = () => {
    const el = rail.current
    if (!el) return
    const start=el.scrollLeft<2
    const end=el.scrollWidth-el.clientWidth-el.scrollLeft<2
    setEdges(old=>old.start===start && old.end===end ? old : {start,end})
  }
  useEffect(()=>{
    const el=rail.current
    if(!el)return
    const observer=new ResizeObserver(check)
    observer.observe(el)
    el.scrollLeft=0
    return ()=>observer.disconnect()
  },[lang,titles.length])
  function move(dir:number){
    const el=rail.current
    if (!el || el.children.length<2) return
    const step=el.children[1].getBoundingClientRect().left-el.children[0].getBoundingClientRect().left
    el.scrollBy({left:dir*step*Math.max(1,Math.floor(el.clientWidth/step)),behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
  }
  return <section className="book-shelf" aria-labelledby="shelf-name">
    <div className="shelf-heading">
      <h2 id="shelf-name">{popular || example ? (de?'Aktuell beliebt':'Popular now') : (de?'Bücher entdecken':'Explore our books')}</h2>
      <div className="shelf-controls">
        <a className="store-link" href={shopHref()} onClick={e=>{
          if(e.metaKey||e.ctrlKey||e.shiftKey)return
          e.preventDefault()
          applyShopFilter({category:'',query:''})
        }}>{de?'Alle Bücher':'All books'}<ArrowRight size={16} aria-hidden/></a>
        {!(edges.start && edges.end) && <>
          <button type="button" disabled={edges.start} aria-controls="book-rail" onClick={()=>move(-1)} aria-label={de?'Vorherige Bücher':'Previous books'}><ChevronLeft size={19}/></button>
          <button type="button" disabled={edges.end} aria-controls="book-rail" onClick={()=>move(1)} aria-label={de?'Weitere Bücher':'More books'}><ChevronRight size={19}/></button>
        </>}
      </div>
    </div>
    {example && <small className="shelf-note">{de?'Vorschau mit Beispielauswahl':'Preview with sample titles'}</small>}
    {popular && <small className="shelf-note">{de?'Nach Klicks auf Amazon-Links in den letzten 30 Tagen':'Based on Amazon link clicks over the last 30 days'}</small>}
    <ul className="reading-list" id="book-rail" ref={rail} onScroll={check}>
      {titles.map(book=>{
        const {main,sub}=splitTitle(book)
        const type=book.category==='geschichten' ? (de?'Bilderbuch':'Picture book') : typeLabelOf(book,lang)
        return <li key={book.id}>
          <a className="reading-pick" href={bookPath(book)}>
            <div className="pick-cover"><Paperback book={book} lazy/></div>
            <span className="store-kicker">{type}</span>
            <h3>{de ? main : main.split(': ')[0]}</h3>
            <p>{teasers.get(book.id) || sub || book.detail}</p>
          </a>
        </li>
      })}
    </ul>
  </section>
}
