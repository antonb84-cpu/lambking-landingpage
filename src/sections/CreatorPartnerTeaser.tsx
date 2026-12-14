import { ArrowRight } from 'lucide-react'
import { useLang } from '@/data/lang'
import { creatorPartnerHref } from '@/data/routes'
import { textsFor } from '@/data/texts'

export default function CreatorPartnerTeaser() {
  const cp = textsFor(useLang()).creatorPartner
  return <a id="creator-partner" className="publisher-row" href={creatorPartnerHref()} title={cp.applyNow}>
    {cp.heroTitle}<ArrowRight size={19} aria-hidden />
  </a>
}
