import { useState } from 'react'
import { Scale } from 'lucide-react'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { Spinner } from '../ui/spinner'
import { ROADMAP_CHANGED } from './zone'
import { decide } from '../../services/planService'
import type { Decision, DecisionOption, Roadmap } from '../../services/planService'
import { formatDay } from '../../utils/dates'
import { useLanguage } from '../../i18n/useLanguage'
import type { Translate } from '../../i18n/translations'

/** Testo di un'opzione, con il numero che la rende confrontabile (ore, giorni, data). */
function optionText(o: DecisionOption, t: Translate, locale: string): { title: string; detail: string } {
  if (o.key.startsWith('add_day_')) return { title: t('roadmap.option.add_day', { day: new Date(2024, 0, (o.weekday ?? 0) + 1).toLocaleDateString(locale, { weekday: 'long' }) }), detail: t('roadmap.option.add_dayDetail') }
  switch (o.key) {
    case 'more_time': return { title: t('roadmap.option.more_time', { minutes: o.minutes ?? 0 }), detail: t('roadmap.option.more_timeDetail', { hours: o.weekly_hours ?? 0 }) }
    case 'less_review': return { title: t('roadmap.option.less_review'), detail: t('roadmap.option.less_reviewDetail', { from: o.final_days ?? 0, to: o.final_days_after ?? 0 }) }
    case 'lighten': {
      // "Cap. 11 · CSS — …" → "Cap. 11": l'elenco resta di una riga o due anche con tanti capitoli.
      const names = (mode: string) => (o.units ?? []).filter((u) => u.mode === mode).map((u) => u.title.split(' · ')[0])
      const parts = (['light', 'skip'] as const).filter((m) => names(m).length).map((m) => `${t(`roadmap.mode.${m}`)}: ${names(m).join(', ')}`)
      return { title: t('roadmap.option.lighten', { hours: o.hours ?? 0 }), detail: parts.join(' · ') }
    }
    case 'move_exam': return { title: t('roadmap.option.move_exam', { date: o.date ? formatDay(o.date, 'long', locale) : '' }), detail: t('roadmap.option.move_examDetail') }
    case 'switch_mode': return { title: t(o.mode === 'parallel' ? 'roadmap.option.parallel' : 'roadmap.option.focus'), detail: t('roadmap.option.switch_modeDetail') }
    case 'later': return { title: t('roadmap.option.later'), detail: t('roadmap.option.laterDetail') }
    case 'light': return { title: t('roadmap.option.light'), detail: t('roadmap.option.lightDetail') }
    case 'extra': return { title: t('roadmap.option.extra'), detail: t('roadmap.option.extraDetail') }
    default: return { title: t('roadmap.option.keep'), detail: t('roadmap.option.keepDetail') }
  }
}

/**
 * Il piano non entra (o un capitolo resta fermo da tanto): 2–4 strade già verificate dal motore, una consigliata.
 * Non cambia nulla finché non si preme "Applica"; "Non ora" la nasconde fino alla settimana dopo.
 */
function DecisionCard({ decision, onApplied }: { decision: Decision; onApplied: (roadmap: Roadmap) => void }) {
  const { t, locale } = useLanguage()
  const [choice, setChoice] = useState(decision.options.find((o) => o.recommended)?.key ?? decision.options[0]?.key ?? '')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')

  const send = async (option: string) => {
    setBusy(option); setError('')
    // La decisione può essere già cambiata altrove: il codice del server non si mostra, si ricarica.
    try { onApplied(await decide(decision.exam_id, option)); window.dispatchEvent(new Event(ROADMAP_CHANGED)) }
    catch { setError(t('roadmap.decision.error')) }
    finally { setBusy(null) }
  }
  const hours = Math.round((decision.deficit_minutes ?? 0) / 6) / 10

  return (
    <section className="flex flex-col gap-3 rounded-lg border border-warning/30 bg-warning/5 p-4" aria-labelledby={`decision-${decision.exam_id}`}>
      <div className="flex items-start gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-warning/15 text-warning" aria-hidden="true"><Scale className="size-4" /></span>
        <div className="flex min-w-0 flex-col gap-0.5">
          <h3 id={`decision-${decision.exam_id}`} className="text-sm font-medium text-balance">
            {decision.kind === 'stuck' ? t('roadmap.decision.stuckTitle', { unit: decision.unit?.title ?? '' }) : t('roadmap.decision.title', { exam: decision.exam })}
          </h3>
          <p className="text-xs text-pretty text-muted-foreground">
            {decision.kind === 'stuck' ? t('roadmap.decision.stuckBody') : t('roadmap.decision.body', { hours })}
          </p>
        </div>
      </div>
      {decision.options.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('roadmap.decision.none')}</p>
      ) : (
        // Radio nativi: le opzioni vanno a capo e crescono col testo (il toggle ha un'altezza fissa).
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">{t('roadmap.decision.choose')}</legend>
          {decision.options.map((o) => {
            const { title, detail } = optionText(o, t, locale)
            return (
              <label key={o.key}
                className="flex cursor-pointer items-start gap-3 rounded-lg border bg-background px-3 py-2.5 transition-colors hover:bg-muted/50 has-checked:border-primary/60 has-checked:bg-primary/10 has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50">
                <input type="radio" name={`decision-${decision.exam_id}`} value={o.key} checked={choice === o.key} onChange={() => setChoice(o.key)}
                  className="mt-0.5 size-4 shrink-0 accent-primary" />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="flex flex-wrap items-center gap-2 text-sm font-medium">{title}{o.recommended && <Badge variant="success">{t('roadmap.decision.recommended')}</Badge>}</span>
                  {detail && <span className="text-xs text-pretty text-muted-foreground">{detail}</span>}
                </span>
              </label>
            )
          })}
        </fieldset>
      )}
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2">
        {decision.options.length > 0 && (
          <Button disabled={busy !== null || !choice} onClick={() => void send(choice)}>{busy === choice && <Spinner data-icon="inline-start" />}{t('roadmap.decision.apply')}</Button>
        )}
        <Button variant="ghost" disabled={busy !== null} onClick={() => void send('dismiss')}>{busy === 'dismiss' && <Spinner data-icon="inline-start" />}{t('roadmap.decision.later')}</Button>
      </div>
    </section>
  )
}

export default DecisionCard
