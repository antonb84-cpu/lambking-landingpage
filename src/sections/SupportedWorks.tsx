import { useState } from 'react'
import { ExternalLink, Landmark } from 'lucide-react'
import RichText from '@/components/RichText'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useLang } from '@/data/lang'
import { SITE } from '@/data/books'
import { textsFor } from '@/data/texts'

type SupportedOrganization = {
  id?: string
  name: string
  url: string
  logo?: string
  logoBackground?: 'light' | 'dark'
  descriptionDe?: string
  descriptionEn?: string
  flyerDe?: string
  flyerEn?: string
}

type SiteWithSupportedOrganizations = {
  supportedOrganizations?: SupportedOrganization[]
}

// Kurze, vollständige Sätze bleiben auch auf kleinen Bildschirmen lesbar.
const summaries: Record<string,{de:string; en:string}> = {
  'betesda-lahr': {
    de: 'Menschen, die aus der Abhängigkeit herausfinden möchten, bekommen hier ein Zuhause auf Zeit und seelsorgerische Begleitung.',
    en: 'People recovering from addiction find a temporary home and pastoral care here.',
  },
  'vision-fuer-asien': {
    de: 'Das Missionswerk bringt das Evangelium zu Menschen in Asien und hilft Waisenkindern und Familien in Not.',
    en: 'The mission shares the Gospel in Asia and helps orphans and families in need.',
  },
  'vera-bike': {
    de: 'Das Team bietet Menschen nach der Reha Arbeit, verteilt Essen an Bedürftige und erzählt von Jesus.',
    en: 'The team offers work after rehabilitation, distributes food to people in need and shares the good news of Jesus.',
  },
}

function DescriptionText({ text, summary, more, less }: { text: string; summary?: string; more: string; less: string }) {
  const [open, setOpen] = useState(false)
  const long = !!summary && !!text
  return (
    <div className="mt-2 flex-1 text-sm leading-relaxed text-muted-foreground">
      <p>
        <RichText text={!open && summary ? summary : text} />
      </p>
      {long ? (
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          className="mt-1 inline-flex min-h-10 items-center text-sm font-bold text-primary underline-offset-4 hover:underline focus-visible:rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {open ? less : more}
        </button>
      ) : null}
    </div>
  )
}

// Hebt die Prozentzahl („10 %") im Satz farbig und größer hervor.
function Emphasis({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\d+\s?%)/).map((part, i) =>
        /^\d+\s?%$/.test(part) ? (
          <span key={i} className="whitespace-nowrap font-display text-[1.25em] font-bold text-accent">
            {part}
          </span>
        ) : (
          <RichText key={i} text={part} />
        ),
      )}
    </>
  )
}

export default function SupportedWorks() {
  const lang = useLang()
  const t = textsFor(lang).supportedWorks
  const [activeFlyer, setActiveFlyer] = useState<{ src: string; organization: string } | null>(null)
  const organizations = ((SITE as unknown as SiteWithSupportedOrganizations).supportedOrganizations ?? []).filter(
    (organization) => organization.name.trim() && organization.url.trim(),
  )

  return (
    <section id="unterstuetzte-werke" className="mission" aria-labelledby="mission-heading">
      <div className="store-width">
        <div className="mission-intro">
          <p className="store-kicker">{lang === 'de' ? 'Wen wir unterstützen' : 'Who we support'}</p>
          <h2 id="mission-heading">{t.title}</h2>
          <p>{lang === 'de' ? 'Mit unseren Büchern möchten wir Kindern die gute Nachricht von Jesus Christus erzählen.' : 'Through our books, we want children to hear the good news of Jesus Christ.'}</p>
          {t.firstBefore || t.firstStrong || t.firstAfter ? (
            <p className="mission-share">
              <Emphasis text={t.firstBefore} />
              {t.firstStrong ? <> {' '}<Emphasis text={t.firstStrong} /></> : null}
              {t.firstAfter ? <> {' '}<Emphasis text={t.firstAfter} /></> : null}
            </p>
          ) : null}
          {t.second ? <p className="mt-3 text-base leading-relaxed text-muted-foreground sm:text-lg"><RichText text={t.second} /></p> : null}
          {t.third ? <p className="mt-3 text-base leading-relaxed text-muted-foreground sm:text-lg"><RichText text={t.third} /></p> : null}
        </div>

        {organizations.length > 0 ? (
          <div className="mission-works">
            {organizations.map((organization, index) => {
              const description =
                lang === 'en'
                  ? organization.descriptionEn || organization.descriptionDe
                  : organization.descriptionDe
              const flyer = lang === 'en'
                ? organization.flyerEn || organization.flyerDe
                : organization.flyerDe || organization.flyerEn
              return (
                <article key={organization.id || index} className="mission-work">
                    <div
                      className={`mission-logo flex items-center justify-center rounded-xl ${
                        organization.logoBackground === 'dark' ? 'bg-primary' : 'bg-card'
                      }`}
                    >
                      {organization.logo ? (
                        <img
                          src={organization.logo}
                          alt=""
                          className="max-h-full max-w-full object-contain"
                          loading="lazy"
                        />
                      ) : (
                        <span className="flex items-center gap-2 font-display text-xl font-semibold text-primary">
                          <Landmark className="h-7 w-7 text-accent" strokeWidth={1.5} aria-hidden />
                          {organization.name}
                        </span>
                      )}
                    </div>
                    <h3 className="mt-4 font-display text-xl font-semibold text-foreground">{organization.name}</h3>
                    <DescriptionText summary={summaries[organization.id ?? '']?.[lang]} text={description || ''} more={t.more} less={t.less} />
                    <div className="mission-links flex flex-wrap items-center justify-center gap-x-5 text-sm font-bold">
                      {flyer ? (
                        <a
                          href={flyer}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-haspopup="dialog"
                          onClick={(event) => {
                            event.preventDefault()
                            setActiveFlyer({ src: flyer, organization: organization.name })
                          }}
                          className="inline-flex min-h-9 items-center text-primary underline-offset-4 hover:underline focus-visible:rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          {t.viewFlyer}
                        </a>
                      ) : null}
                      <a
                        href={organization.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-9 items-center gap-1.5 text-primary underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <span className="sr-only">{organization.name} · </span>
                        {lang === 'de' ? 'Zur Website' : 'Visit website'}
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                      </a>
                    </div>
                </article>
              )
            })}
          </div>
        ) : null}
      </div>

      <Dialog open={!!activeFlyer} onOpenChange={(open) => !open && setActiveFlyer(null)}>
        <DialogContent className="flex h-[92vh] w-[96vw] max-w-5xl flex-col overflow-hidden p-4 sm:p-6">
          <DialogHeader className="shrink-0 pr-8 text-left">
            <DialogTitle className="font-display text-2xl font-semibold">
              {t.flyerTitle}: {activeFlyer?.organization}
            </DialogTitle>
            <DialogDescription>{t.flyerDescription}</DialogDescription>
          </DialogHeader>
          {activeFlyer ? (
            <div className="min-h-0 flex-1 overflow-hidden rounded-xl border border-border bg-secondary/40">
              {/\.pdf(?:\?|$)/i.test(activeFlyer.src) ? (
                <iframe
                  src={activeFlyer.src}
                  title={`${t.flyerTitle}: ${activeFlyer.organization}`}
                  className="h-full min-h-[60vh] w-full bg-white"
                />
              ) : (
                <div className="flex h-full min-h-[60vh] items-center justify-center overflow-auto p-3">
                  <img
                    src={activeFlyer.src}
                    alt={`${t.flyerTitle}: ${activeFlyer.organization}`}
                    className="max-h-full max-w-full object-contain shadow-lg"
                  />
                </div>
              )}
            </div>
          ) : null}
          {activeFlyer ? (
            <a
              href={activeFlyer.src}
              target="_blank"
              rel="noopener noreferrer"
              className="mx-auto inline-flex shrink-0 items-center gap-2 font-bold text-primary underline-offset-4 hover:underline"
            >
              {t.openFlyerNewTab}
              <ExternalLink className="h-4 w-4" aria-hidden />
            </a>
          ) : null}
        </DialogContent>
      </Dialog>
    </section>
  )
}
