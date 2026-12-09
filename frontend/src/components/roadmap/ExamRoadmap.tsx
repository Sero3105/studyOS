import { useCallback, useEffect, useState } from 'react'
import { ChevronRight, Route, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import DatePicker from '../ui/DatePicker'
import Segmented from '../ui/Segmented'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '../ui/collapsible'
import { Field, FieldDescription, FieldLabel } from '../ui/field'
import { Input } from '../ui/input'
import { Progress } from '../ui/progress'
import { Spinner } from '../ui/spinner'
import DaysOffPicker from '../exams/DaysOffPicker'
import { ZONE } from './zone'
import { updateExam } from '../../services/examService'
import type { DatedExam, Exam } from '../../services/examService'
import { getRoadmap, startExamPlan, stopExamPlan } from '../../services/planService'
import type { ExamPlanPayload, RoadmapExam } from '../../services/planService'
import { ApiError } from '../../services/apiClient'
import { addDays, formatDay, todayIso } from '../../utils/dates'
import { amountText } from '../../utils/roadmap'
import { errorMessage } from '../../utils/errors'
import { useLanguage } from '../../i18n/useLanguage'
import type { TranslationKey } from '../../i18n/translations'

const hours = (minutes: number) => Math.round(minutes / 6) / 10

/**
 * L'esame nella tabella di marcia. Fuori: si sceglie da quando, tipo d'esame e appelli successivi, poi "Avvia".
 * Dentro: quando finisci la prima passata (stima probabile e prudente), quanto margine resta, cosa c'è questa settimana.
 * Nessun task in calendario: il piano si ricalcola ogni giorno nella schermata Oggi.
 */
function ExamRoadmap({ exam, topicsKey, onSaved, onSave }: {
  exam: DatedExam
  /** Cambia con argomenti e materiale: lo stato si ricalcola. */
  topicsKey: string
  onSaved: (exam: Exam) => void
  onSave: (request: () => Promise<Exam>, failure?: TranslationKey) => Promise<void>
}) {
  const { t, locale } = useLanguage()
  const today = todayIso()
  const lastDay = addDays(exam.exam_date, -1)
  const active = exam.plan_start !== null
  const [status, setStatus] = useState<RoadmapExam | null>(null)
  const [editing, setEditing] = useState(!active)
  const [form, setForm] = useState<ExamPlanPayload>({ plan_start: exam.plan_start ?? today, exam_type: exam.exam_type, priority: exam.priority, alt_dates: exam.alt_dates })
  const [finalDays, setFinalDays] = useState(exam.final_days?.toString() ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    if (!active) return
    getRoadmap().then((r) => setStatus(r.exams.find((e) => e.exam_id === exam.id) ?? null)).catch(() => setStatus(null))
  }, [active, exam.id])
  // `exam` cambia a ogni salvataggio (priorità, appelli, fase finale): la proiezione si ricalcola.
  useEffect(load, [load, topicsKey, exam])

  const save = async () => {
    setBusy(true); setError('')
    const days = Number(finalDays)
    if (finalDays.trim() && !(Number.isInteger(days) && days >= 1 && days <= 14)) { setError(t('roadmap.error.finalDays')); setBusy(false); return }
    try {
      const saved = await startExamPlan(exam.id, { ...form, ...(finalDays.trim() && days > 0 ? { final_days: days } : { clear_final_days: true }) })
      onSaved(saved); setEditing(false)
    } catch (e) {
      const code = e instanceof ApiError && e.status === 422 ? e.message : ''
      setError(['no_subject', 'too_close', 'no_date'].includes(code) ? t(`roadmap.error.${code}` as TranslationKey) : errorMessage(e, t('roadmap.error.generic')))
    } finally { setBusy(false) }
  }
  const stop = async () => {
    setBusy(true)
    try { await stopExamPlan(exam.id); onSaved({ ...exam, plan_start: null }); setEditing(true); setStatus(null) }
    catch (e) { setError(errorMessage(e, t('roadmap.error.generic'))) }
    finally { setBusy(false) }
  }
  const saveDaysOff = (days: string[]) => void onSave(() => updateExam(exam.id, { plan_days_off: days }), 'plan.daysOffError')
  const range = status?.week.range

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-primary/25 bg-primary/5 p-3 sm:p-4">
      <div className="flex items-center gap-2">
        <Route className="size-4 text-primary" aria-hidden="true" />
        <span className="flex-1 text-sm font-medium">{t('roadmap.title')}</span>
        {active && status && (() => { const Z = ZONE[status.zone]; return <Badge variant={Z.variant} className="gap-1"><Z.icon aria-hidden="true" />{t(`roadmap.zone.${status.zone}`)}</Badge> })()}
      </div>

      {active && status && (
        <div className="flex flex-col gap-3 text-sm" role="status">
          {status.phase === 'final' ? (
            <p>{t('roadmap.status.final', { date: formatDay(exam.exam_date, 'long', locale) })}</p>
          ) : status.t50 ? (
            <p>{t('roadmap.status.projection', {
              from: formatDay(status.t50, 'long', locale), to: formatDay(status.p80 ?? status.t50, 'long', locale),
              final: formatDay(status.final_start, 'long', locale),
            })}</p>
          ) : (
            <p className="text-destructive">{t('roadmap.status.noFit')}</p>
          )}
          {status.phase === 'first' && status.buffer_minutes > 0 && (
            <div className="flex flex-col gap-1">
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>{t('roadmap.status.buffer', { hours: hours(status.buffer_minutes) })}</span>
                <span className="font-mono">{t('roadmap.status.bufferUsed', { pct: Math.round(status.buffer_used * 100) })}</span>
              </div>
              <Progress value={status.buffer_used * 100} aria-label={t('roadmap.status.bufferLabel')}
                className={cn('h-1.5', status.buffer_used > 0.5 ? '[&>*]:bg-warning' : '[&>*]:bg-success')} />
            </div>
          )}
          <p className="text-xs text-muted-foreground">
            {t('roadmap.status.week', { min: hours(status.week.min), target: hours(status.week.target), done: hours(status.week.done) })}
            {range?.from && range.to && ` · ${range.from.title} ${amountText(range.from, t)}${range.to.id !== range.from.id ? ` → ${range.to.title}` : ''}`}
          </p>
          <p className="text-xs text-muted-foreground">
            {t('roadmap.status.units', { left: status.units_left, total: status.units_total })}
            {' · '}{status.initial_estimate ? t('roadmap.status.initial') : t('roadmap.status.pace', { value: status.minutes_per_page.toLocaleString(locale) })}
          </p>
        </div>
      )}

      {editing ? (
        <div className="flex flex-col gap-3">
          {!active && <p className="text-sm text-muted-foreground">{t('roadmap.intro')}</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field>
              <FieldLabel htmlFor={`road-start-${exam.id}`}>{t('roadmap.form.start')}</FieldLabel>
              <DatePicker id={`road-start-${exam.id}`} required min={today} max={lastDay} value={form.plan_start ?? today} onChange={(v) => setForm({ ...form, plan_start: v })} aria-label={t('roadmap.form.start')} />
            </Field>
            <Field>
              <FieldLabel>{t('roadmap.form.type')}</FieldLabel>
              <Segmented label={t('roadmap.form.type')} value={form.exam_type ?? 'oral'} onChange={(exam_type) => setForm({ ...form, exam_type })}
                options={(['oral', 'written', 'written_oral'] as const).map((v) => ({ value: v, label: t(`roadmap.type.${v}`) }))} />
            </Field>
          </div>
          <Collapsible>
            <CollapsibleTrigger asChild>
              <Button variant="ghost" size="sm" className="group/adv -ml-2 w-fit text-muted-foreground">
                <ChevronRight data-icon="inline-start" className="transition-transform group-data-[state=open]/adv:rotate-90" aria-hidden="true" />{t('roadmap.form.more')}
              </Button>
            </CollapsibleTrigger>
            <CollapsibleContent className="flex flex-col gap-3 pt-2">
              <Field>
                <FieldLabel>{t('roadmap.form.priority')}</FieldLabel>
                <Segmented label={t('roadmap.form.priority')} value={String(form.priority ?? 2)} onChange={(v) => setForm({ ...form, priority: Number(v) })}
                  options={['1', '2', '3'].map((v) => ({ value: v, label: t(`roadmap.priority.${v}` as TranslationKey) }))} />
                <FieldDescription>{t('roadmap.form.priorityHint')}</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor={`road-alt-${exam.id}`}>{t('roadmap.form.altDates')}</FieldLabel>
                <div className="flex flex-wrap items-center gap-2">
                  <DaysOffPicker id={`road-alt-${exam.id}`} min={addDays(exam.exam_date, 1)} max={addDays(exam.exam_date, 365)} value={form.alt_dates ?? []} onChange={(alt_dates) => setForm({ ...form, alt_dates })} />
                  {(form.alt_dates ?? []).map((d) => (
                    <Badge key={d} variant="secondary" className="h-7 gap-1 pr-1">
                      {formatDay(d, 'short', locale)}
                      <button type="button" className="rounded-sm p-0.5 hover:bg-background/50" onClick={() => setForm({ ...form, alt_dates: (form.alt_dates ?? []).filter((x) => x !== d) })} aria-label={t('roadmap.form.removeAlt', { day: formatDay(d, 'long', locale) })}>
                        <X className="size-3" aria-hidden="true" />
                      </button>
                    </Badge>
                  ))}
                </div>
                <FieldDescription>{t('roadmap.form.altHint')}</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor={`road-final-${exam.id}`}>{t('roadmap.form.finalDays')}</FieldLabel>
                <Input id={`road-final-${exam.id}`} className="w-24 font-mono" type="number" min={1} max={14} placeholder={t('roadmap.form.auto')} value={finalDays} onChange={(e) => setFinalDays(e.target.value)} />
                <FieldDescription>{t('roadmap.form.finalHint')}</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor={`road-off-${exam.id}`}>{t('plan.daysOff')}</FieldLabel>
                <DaysOffPicker id={`road-off-${exam.id}`} min={today} max={lastDay} value={exam.plan_days_off.filter((d) => d >= today)} onChange={saveDaysOff} />
              </Field>
            </CollapsibleContent>
          </Collapsible>
          {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy} onClick={() => void save()}>{busy && <Spinner data-icon="inline-start" />}{active ? t('roadmap.form.save') : t('roadmap.form.startButton')}</Button>
            {active && <Button variant="ghost" onClick={() => setEditing(false)}>{t('common.cancel')}</Button>}
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => setEditing(true)}>{t('roadmap.form.edit')}</Button>
          <Button variant="ghost" size="sm" disabled={busy} onClick={() => void stop()}>{t('roadmap.form.stop')}</Button>
        </div>
      )}
    </div>
  )
}

export default ExamRoadmap
