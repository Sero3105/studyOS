import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BatteryLow, BookOpen, CalendarClock, ChevronRight, FileText, Layers, Mic, PenLine, Play, RotateCw, Shuffle, Sparkles, SquareCheck } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'
import SubjectDot from '../ui/SubjectDot'
import MoreLink from '../ui/MoreLink'
import Segmented from '../ui/Segmented'
import { Alert, AlertDescription } from '../ui/alert'
import { Button } from '../ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '../ui/card'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '../ui/collapsible'
import { Label } from '../ui/label'
import { Skeleton } from '../ui/skeleton'
import { Switch } from '../ui/switch'
import { ToggleGroup, ToggleGroupItem } from '../ui/toggle-group'
import { EmptyState, ErrorNotice } from '../ui/Feedback'
import DecisionCard from '../roadmap/DecisionCard'
import { ROADMAP_CHANGED } from '../roadmap/zone'
import { getTasks } from '../../services/taskService'
import { getCards } from '../../services/cardService'
import { getSubjects } from '../../services/subjectService'
import type { Subject } from '../../services/subjectService'
import { getExams } from '../../services/examService'
import { getSessions } from '../../services/sessionService'
import { getRoadmap } from '../../services/planService'
import type { Notice, PlanSession, Reason, Roadmap, SegmentKind } from '../../services/planService'
import { todaySuggestions } from '../../utils/planning'
import type { Suggestion } from '../../utils/planning'
import { sessionFor } from '../../utils/pomodoro'
import { amountText, timerConfig } from '../../utils/roadmap'
import { formatDay, formatMinutes, relativeDay, todayIso } from '../../utils/dates'
import { errorMessage } from '../../utils/errors'
import { useLanguage } from '../../i18n/useLanguage'
import type { Translate } from '../../i18n/translations'

type Manual = Exclude<Suggestion, { kind: 'exam' }>
const ICONS: Record<Manual['kind'], LucideIcon> = { block: CalendarClock, review: RotateCw, cards: Layers, task: SquareCheck }
const ICON_TONE: Record<Manual['kind'], string> = { block: 'text-primary', review: 'text-info', cards: 'text-chart-3', task: 'text-foreground' }

const SEG: Record<SegmentKind, { icon: LucideIcon; tone: string; bar: string }> = {
  recall: { icon: RotateCw, tone: 'bg-info/15 text-info', bar: 'bg-info' },
  new: { icon: BookOpen, tone: 'bg-primary/15 text-primary', bar: 'bg-primary' },
  exercises: { icon: PenLine, tone: 'bg-primary/15 text-primary', bar: 'bg-primary' },
  self_test: { icon: Sparkles, tone: 'bg-chart-3/15 text-chart-3', bar: 'bg-chart-3' },
  oral_sim: { icon: Mic, tone: 'bg-warning/15 text-warning', bar: 'bg-warning' },
  mock_exam: { icon: FileText, tone: 'bg-warning/15 text-warning', bar: 'bg-warning' },
  mixed: { icon: Shuffle, tone: 'bg-info/15 text-info', bar: 'bg-info' },
}
const CHIPS = [30, 60, 90, 120, 180, 240]

// Il check-in vale per oggi: riaprendo la dashboard resta, domani riparte vuoto.
const CHECKIN = 'studyos.checkin'
const readCheckin = (): { minutes: number | null; low: boolean } => {
  try {
    const saved = JSON.parse(sessionStorage.getItem(CHECKIN) ?? 'null') as { day: string; minutes: number | null; low: boolean } | null
    if (saved?.day === todayIso()) return { minutes: saved.minutes, low: saved.low }
  } catch { /* valore corrotto: si riparte */ }
  return { minutes: null, low: false }
}

function reasonText(r: Reason, t: Translate): string {
  switch (r.code) {
    case 'quota': return t('roadmap.reason.quota', { exam: r.exam ?? '', minutes: formatMinutes(r.minutes ?? 0), days: r.days_left ?? 0 })
    case 'final_phase': return t('roadmap.reason.final_phase', { exam: r.exam ?? '', days: r.days_left ?? 0 })
    case 'focus_days': return t('roadmap.reason.focus_days', { exam: r.exam ?? '' })
    case 'cumulative': return t('roadmap.reason.cumulative')
    case 'ahead': return t('roadmap.reason.ahead')
    case 'done_today': return t('roadmap.reason.done_today', { minutes: formatMinutes(r.minutes ?? 0) })
  }
}

function noticeText(n: Notice, t: Translate, locale: string): string {
  switch (n.code) {
    case 'redistributed': return t('roadmap.notice.redistributed', { exam: n.exam, minutes: formatMinutes(n.minutes) })
    case 'jolly': return t('roadmap.notice.jolly', { used: n.used, of: n.of })
    case 'tight': return t('roadmap.notice.tight', { exam: n.exam, date: formatDay(n.date, 'long', locale) })
    case 'target_changed': return t('roadmap.notice.target_changed', { exam: n.exam, from: formatMinutes(n.from), to: formatMinutes(n.to) })
  }
}

/** Una sessione proposta: minuti grandi, materia, i pezzi in ordine (richiamo → materiale nuovo → richiamo libero), "Inizia". */
function SessionView({ session, subject, block, primary }: { session: PlanSession; subject?: Subject; block: number; primary: boolean }) {
  const { t } = useLanguage()
  const navigate = useNavigate()
  const total = session.segments.reduce((sum, s) => sum + s.minutes, 0) || 1
  const segTitle = (kind: SegmentKind, units: PlanSession['segments'][number]['units']) => {
    if (kind === 'new' || kind === 'exercises') return units.map((u) => `${u.title} · ${amountText(u, t)}`).join(' → ')
    if (kind === 'self_test') return t('roadmap.segTitle.self_test')
    return t(`roadmap.segTitle.${kind}`, { units: units.map((u) => u.title).join(', ') })
  }

  return (
    <div className="flex flex-col gap-4 rounded-lg border bg-muted/20 p-4">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="font-mono text-3xl leading-none font-semibold tracking-tight tabular-nums">{formatMinutes(session.minutes)}</span>
          <span className="flex min-w-0 items-center gap-1.5 text-sm text-muted-foreground">
            {subject && <SubjectDot subject={subject} />}
            <span className="min-w-0 truncate">{session.exam}</span>
            {session.phase === 'final' && <span className="text-xs text-warning">· {t('roadmap.phase.final')}</span>}
          </span>
        </div>
        <Button size={primary ? 'lg' : 'default'} variant={primary ? 'default' : 'secondary'}
          onClick={() => navigate('/timer', { state: timerConfig(session, subject?.name ?? session.exam, block, t) })}>
          <Play data-icon="inline-start" aria-hidden="true" />{t('roadmap.today.start')}
        </Button>
      </div>
      <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
        {session.segments.map((s, i) => <span key={i} className={cn('rounded-full', SEG[s.kind].bar)} style={{ width: `${(s.minutes / total) * 100}%` }} />)}
      </div>
      <ol className="flex flex-col gap-3">
        {session.segments.map((s, i) => {
          const Icon = SEG[s.kind].icon
          const weak = s.units.some((u) => u.weak)
          return (
            <li key={i} className="flex items-center gap-3">
              <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-lg [&_svg]:size-4', SEG[s.kind].tone)} aria-hidden="true"><Icon /></span>
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-sm font-medium break-words">{segTitle(s.kind, s.units)}</span>
                <span className="text-xs text-muted-foreground">
                  {t(`roadmap.segKind.${s.kind}`)} · <span className="font-mono tabular-nums">{s.minutes}′</span>
                  {s.units.some((u) => u.finishes) && ` · ${t('roadmap.today.finishes')}`}
                  {weak && ` · ${t('roadmap.today.weak')}`}
                </span>
              </span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

/**
 * "Oggi": quanto tempo hai (o lo stima lui), la sessione suggerita dalla tabella di marcia nell'ordine del corso, fino a
 * tre alternative, il perché. Sotto, le cose fissate a mano: blocchi orari, ripassi, flashcard, task in scadenza.
 */
function TodayPlan() {
  const { t, locale } = useLanguage()
  const navigate = useNavigate()
  const [checkin, setCheckin] = useState(readCheckin)
  const [editingCheckin, setEditingCheckin] = useState(false)
  const [roadmap, setRoadmap] = useState<Roadmap | null>(null)
  const [error, setError] = useState('')
  const [manual, setManual] = useState<Manual[] | null>(null)
  const [subjects, setSubjects] = useState<Subject[]>([])
  const [view, setView] = useState('recommended')

  const load = useCallback(() => {
    setError('')
    getRoadmap(checkin.minutes, checkin.low ? 'low' : null).then((r) => { setRoadmap(r); setView('recommended') })
      .catch((e) => setError(errorMessage(e, t('roadmap.today.loadError'))))
  }, [checkin, t])
  useEffect(() => { queueMicrotask(load) }, [load])
  // Decisione applicata altrove (revisione settimanale): stessa tabella di marcia, si ricarica.
  useEffect(() => { window.addEventListener(ROADMAP_CHANGED, load); return () => window.removeEventListener(ROADMAP_CHANGED, load) }, [load])

  useEffect(() => {
    Promise.all([getTasks(), getCards(), getSubjects(), getExams(), getSessions()])
      .then(([tasks, cards, subjectList, exams, sessions]) => {
        setSubjects(subjectList)
        setManual(todaySuggestions({ tasks, cards, subjects: subjectList, exams, sessions }, todayIso()).filter((s): s is Manual => s.kind !== 'exam'))
      })
      // Di contorno: se fallisce la dashboard resta utilizzabile.
      .catch(() => setManual([]))
  }, [])

  const saveCheckin = (next: { minutes: number | null; low: boolean }) => {
    sessionStorage.setItem(CHECKIN, JSON.stringify({ day: todayIso(), ...next }))
    setCheckin(next)
  }

  if (roadmap === null && !error) return <Skeleton className="h-72" aria-hidden="true" />

  const day = roadmap?.day
  const active = (roadmap?.exams.length ?? 0) > 0
  const sessions = view === 'recommended' ? day?.recommended ?? [] : day?.alternatives.find((a) => a.kind === view)?.sessions ?? []
  const subjectOf = (id: number) => subjects.find((s) => s.id === id)

  const manualLabel = (s: Manual) => {
    switch (s.kind) {
      case 'block': return { title: s.task.title, meta: t('today.block', { time: s.task.scheduled_time!.slice(0, 5), minutes: s.task.planned_minutes ?? 25 }) }
      case 'review': return { title: s.task.title.replace(/^↻\s*/, ''), meta: t('today.review') }
      case 'cards': return { title: t('today.cards', { count: s.count }), meta: t('today.cardsMeta') }
      case 'task': return { title: s.task.title, meta: s.task.due_date && s.task.due_date < todayIso() ? t('roadmap.today.due', { when: relativeDay(s.task.due_date, locale).toLowerCase() }) : t('today.dueToday') }
    }
  }
  const startManual = (s: Manual) => {
    if (s.kind === 'cards') navigate('/cards')
    else navigate('/timer', { state: sessionFor(s.subject, s.topic, s.task) })
  }

  return (
    <Card className={cn(active && 'ring-1 ring-primary/20')}>
      <CardHeader>
        <CardTitle><h2 id="dash-today-title">{t('today.title')}</h2></CardTitle>
        <CardAction><MoreLink to="/timer">{t('roadmap.today.choose')}</MoreLink></CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {error && <ErrorNotice message={error} onRetry={load} />}

        {active && day && (
          <>
            {editingCheckin || (checkin.minutes === null && !checkin.low) ? (
              <div className="flex flex-col gap-3">
                <div className="flex flex-col gap-2">
                  <span className="text-sm font-medium" id="checkin-label">{t('roadmap.checkin.question')}</span>
                  <ToggleGroup type="single" variant="outline" spacing={0} aria-labelledby="checkin-label" className="max-w-full flex-wrap"
                    value={checkin.minutes === null ? 'auto' : String(checkin.minutes)}
                    onValueChange={(v) => { if (v) { saveCheckin({ ...checkin, minutes: v === 'auto' ? null : Number(v) }); setEditingCheckin(false) } }}>
                    <ToggleGroupItem value="auto" className="data-[state=on]:bg-primary/10 data-[state=on]:text-primary">{t('roadmap.checkin.auto', { minutes: formatMinutes(day.available) })}</ToggleGroupItem>
                    {CHIPS.map((m) => <ToggleGroupItem key={m} value={String(m)} className="font-mono tabular-nums data-[state=on]:bg-primary/10 data-[state=on]:text-primary">{formatMinutes(m)}</ToggleGroupItem>)}
                  </ToggleGroup>
                </div>
                <div className="flex items-center gap-2">
                  <Switch id="checkin-low" checked={checkin.low} onCheckedChange={(low) => saveCheckin({ ...checkin, low })} />
                  <Label htmlFor="checkin-low" className="font-normal">{t('roadmap.checkin.low')}</Label>
                </div>
              </div>
            ) : (
              <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                {checkin.low && <BatteryLow className="size-3.5 text-warning" aria-label={t('roadmap.checkin.low')} />}
                <span>{t('roadmap.checkin.summary', { minutes: formatMinutes(day.available) })}</span>
                <Button variant="link" size="sm" className="h-auto p-0 text-xs" onClick={() => setEditingCheckin(true)}>{t('roadmap.checkin.change')}</Button>
              </p>
            )}

            {roadmap.decision && <DecisionCard key={`${roadmap.decision.exam_id}-${roadmap.decision.kind}-${roadmap.decision.options.map((o) => o.key).join()}`} decision={roadmap.decision} onApplied={setRoadmap} />}
            {roadmap.notices.length > 0 && (
              <Alert className="border-info/30 bg-info/5">
                <AlertDescription className="flex flex-col gap-1 text-pretty">{roadmap.notices.map((n, i) => <span key={i}>{noticeText(n, t, locale)}</span>)}</AlertDescription>
              </Alert>
            )}

            {day.rest ? (
              <EmptyState compact title={t('roadmap.today.restTitle')}>{t('roadmap.today.restBody')}</EmptyState>
            ) : day.recommended.length === 0 && view === 'recommended' ? (
              <EmptyState compact title={t('roadmap.today.doneTitle')}>{t('roadmap.today.doneBody')}</EmptyState>
            ) : null}

            {day.alternatives.length > 0 && (
              <Segmented label={t('roadmap.today.alternatives')} value={view} onChange={setView}
                options={[{ value: 'recommended', label: t('roadmap.alt.recommended') }, ...day.alternatives.map((a) => ({ value: a.kind, label: t(`roadmap.alt.${a.kind}`) }))]} />
            )}
            {sessions.length > 0 && (
              <div key={view} className="flex flex-col gap-3 animate-in duration-200 fade-in-0 slide-in-from-bottom-1">
                {sessions.map((s, i) => <SessionView key={`${s.exam_id}-${i}`} session={s} subject={subjectOf(s.subject_id)} block={day.block} primary={i === 0} />)}
              </div>
            )}

            {day.reasons.length > 0 && (
              <Collapsible>
                <CollapsibleTrigger asChild>
                  <Button variant="ghost" size="sm" className="group/why -ml-2 w-fit text-muted-foreground">
                    <ChevronRight data-icon="inline-start" className="transition-transform group-data-[state=open]/why:rotate-90" aria-hidden="true" />{t('roadmap.today.why')}
                  </Button>
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <ul className="flex list-disc flex-col gap-1 pt-1 pl-6 text-sm text-pretty text-muted-foreground">
                    {day.reasons.map((r, i) => <li key={i}>{reasonText(r, t)}</li>)}
                  </ul>
                </CollapsibleContent>
              </Collapsible>
            )}
          </>
        )}

        {roadmap && !active && (
          <EmptyState compact title={t('roadmap.today.noneTitle')} action={<MoreLink to="/subjects">{t('roadmap.today.noneAction')}</MoreLink>}>
            {t('roadmap.today.noneBody')}
          </EmptyState>
        )}

        {manual && manual.length > 0 && (
          <div className="flex flex-col gap-1">
            {active && <h3 className="text-xs font-medium text-muted-foreground">{t('roadmap.today.fixed')}</h3>}
            <ol className="-mx-2 flex flex-col" aria-labelledby="dash-today-title">
              {manual.map((s) => {
                const Icon = ICONS[s.kind]
                const { title, meta } = manualLabel(s)
                const subject = s.kind === 'cards' ? undefined : s.subject
                return (
                  <li className="flex items-center gap-3 rounded-lg px-2 py-2.5 transition-colors hover:bg-muted/50" key={s.kind === 'cards' ? 'cards' : `task-${s.task.id}`}>
                    <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted [&_svg]:size-4', ICON_TONE[s.kind])} aria-hidden="true"><Icon /></span>
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="text-sm font-medium break-words">{title}</span>
                      <span className="flex min-w-0 items-start gap-1.5 text-xs text-muted-foreground">
                        {subject && <SubjectDot subject={subject} className="mt-1" />}
                        <span className="min-w-0">{subject ? `${subject.name} · ${meta}` : meta}</span>
                      </span>
                    </span>
                    <Button variant="secondary" size="sm" onClick={() => startManual(s)} aria-label={s.kind === 'cards' ? t('today.openCards') : t('today.startOn', { title })}>
                      {s.kind === 'cards' ? <Layers data-icon="inline-start" aria-hidden="true" /> : <Play data-icon="inline-start" aria-hidden="true" />}
                      <span className="hidden sm:inline">{s.kind === 'cards' ? t('today.review_') : t('today.start')}</span>
                    </Button>
                  </li>
                )
              })}
            </ol>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export default TodayPlan
