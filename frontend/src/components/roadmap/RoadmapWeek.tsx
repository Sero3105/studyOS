import { useEffect, useState } from 'react'
import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Badge } from '../ui/badge'
import DecisionCard from './DecisionCard'
import { ROADMAP_CHANGED, ZONE } from './zone'
import { getRoadmap } from '../../services/planService'
import type { Roadmap, RoadmapExam } from '../../services/planService'
import { formatDay, formatMinutes } from '../../utils/dates'
import { useLanguage } from '../../i18n/useLanguage'

/** Settimana di un esame: frase prima, poi la fascia obiettivo (min–target) con il fatto come riempimento. */
function ExamWeek({ exam }: { exam: RoadmapExam }) {
  const { t, locale } = useLanguage()
  const { min, target, done } = exam.week
  const scale = Math.max(target, done, 1) * 1.1
  const pct = (v: number) => `${Math.min(100, (v / scale) * 100)}%`
  const Zone = ZONE[exam.zone]
  const sentence = done >= min
    ? t('roadmap.week.inRange', { done: formatMinutes(done) })
    : t('roadmap.week.below', { done: formatMinutes(done), min: formatMinutes(min) })

  return (
    <li className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="min-w-0 text-sm font-medium break-words">{exam.title}</span>
        <Badge variant={Zone.variant} className="gap-1"><Zone.icon aria-hidden="true" />{t(`roadmap.zone.${exam.zone}`)}</Badge>
      </div>
      <p className="text-sm text-pretty">{sentence}</p>
      <div className="relative h-2 rounded-full bg-muted" aria-hidden="true">
        <span className="absolute inset-y-0 rounded-full bg-primary/20" style={{ left: pct(min), width: `calc(${pct(target)} - ${pct(min)})` }} />
        <span className={cn('absolute inset-y-0 left-0 rounded-full', done >= min ? 'bg-primary' : 'bg-primary/60')} style={{ width: pct(done) }} />
      </div>
      <p className="text-xs text-muted-foreground">
        {t('roadmap.week.band', { min: formatMinutes(min), target: formatMinutes(target) })}
        {exam.t50 && ` · ${t('roadmap.week.projection', { date: formatDay(exam.t50, 'long', locale) })}`}
        {exam.phase === 'first' && exam.buffer_minutes > 0 && ` · ${t('roadmap.week.buffer', { pct: Math.round((1 - exam.buffer_used) * 100) })}`}
      </p>
    </li>
  )
}

/** Tabella di marcia nella revisione settimanale: obiettivo per esame, proiezione, margine e l'eventuale decisione. */
function RoadmapWeek() {
  const { t } = useLanguage()
  const [roadmap, setRoadmap] = useState<Roadmap | null>(null)
  useEffect(() => {
    const load = () => { getRoadmap().then(setRoadmap).catch(() => setRoadmap(null)) }
    load(); window.addEventListener(ROADMAP_CHANGED, load)
    return () => window.removeEventListener(ROADMAP_CHANGED, load)
  }, [])
  if (!roadmap || roadmap.exams.length === 0) return null
  const inRange = roadmap.exams.every((e) => e.week.done >= e.week.min)

  return (
    <section className="flex flex-col gap-3 rounded-lg border bg-muted/20 p-4" aria-labelledby="review-roadmap">
      <div className="flex flex-col gap-0.5">
        <h3 id="review-roadmap" className="text-sm font-medium">{t('roadmap.title')}</h3>
        {inRange && <p className="flex items-center gap-1.5 text-xs text-success"><Check className="size-3.5" aria-hidden="true" />{t('roadmap.week.allInRange')}</p>}
      </div>
      <ul className="flex flex-col divide-y">{roadmap.exams.map((e) => <ExamWeek key={e.exam_id} exam={e} />)}</ul>
      {roadmap.decision && <DecisionCard key={`${roadmap.decision.exam_id}-${roadmap.decision.kind}-${roadmap.decision.options.map((o) => o.key).join()}`} decision={roadmap.decision} onApplied={setRoadmap} />}
    </section>
  )
}

export default RoadmapWeek
