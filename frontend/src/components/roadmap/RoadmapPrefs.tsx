import { useEffect, useRef, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import Segmented from '../ui/Segmented'
import { Button } from '../ui/button'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '../ui/collapsible'
import { Field, FieldDescription, FieldLabel, FieldLegend, FieldSet } from '../ui/field'
import { InputGroup, InputGroupAddon, InputGroupInput, InputGroupText } from '../ui/input-group'
import { NativeSelect, NativeSelectOption } from '../ui/native-select'
import { Skeleton } from '../ui/skeleton'
import { Switch } from '../ui/switch'
import { ErrorNotice } from '../ui/Feedback'
import { getPlanPrefs, savePlanPrefs } from '../../services/planService'
import type { DayLevel, StudyPrefs } from '../../services/planService'
import { formatMinutes } from '../../utils/dates'
import { errorMessage } from '../../utils/errors'
import { useLanguage } from '../../i18n/useLanguage'

// Stessi valori del backend (schemas/plan_schemas.py PRESETS): il preset riempie i campi visibili.
const PRESETS: Record<'relaxed' | 'balanced' | 'intense', Partial<StudyPrefs>> = {
  relaxed: { weekly_hours: 10, daily_max_minutes: 180, jolly_per_week: 2, buffer_pct: 20, block: 25 },
  balanced: { weekly_hours: 15, daily_max_minutes: 240, jolly_per_week: 1, buffer_pct: 15, block: 50 },
  intense: { weekly_hours: 23, daily_max_minutes: 360, jolly_per_week: 1, buffer_pct: 10, block: 50 },
}
const LEVELS: DayLevel[] = ['off', 'light', 'normal', 'full']
const LEVEL_W: Record<DayLevel, number> = { off: 0, light: 0.5, normal: 1, full: 1.4 }

/**
 * Preferenze della tabella di marcia. Base: ritmo (preset), ore a settimana, com'è ogni giorno, durata dei blocchi.
 * Avanzate: il resto. Ogni modifica si salva da sola; il motore riparte dalla settimana nuova senza perdere lo storico.
 */
function RoadmapPrefs() {
  const { t, locale } = useLanguage()
  const [prefs, setPrefs] = useState<StudyPrefs | null>(null)
  const [hours, setHours] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const timer = useRef<number>(undefined)

  useEffect(() => {
    getPlanPrefs().then((p) => { setPrefs(p); setHours(String(p.weekly_hours)) }).catch((e) => setError(errorMessage(e, t('roadmap.prefs.loadError'))))
  }, [t])

  const update = (patch: Partial<StudyPrefs>, custom = true) => {
    if (!prefs) return
    const next = { ...prefs, ...patch, ...(custom && !('preset' in patch) ? { preset: 'custom' as const } : {}) }
    setPrefs(next); setSaved(false)
    window.clearTimeout(timer.current)
    // Raffica di clic (giorni, ore) → un salvataggio solo.
    timer.current = window.setTimeout(() => {
      // La risposta non sostituisce lo stato: un clic arrivato nel frattempo andrebbe perso.
      savePlanPrefs(next).then(() => setSaved(true)).catch((e) => setError(errorMessage(e, t('roadmap.prefs.saveError'))))
    }, 400)
  }

  if (error && !prefs) return <ErrorNotice message={error} />
  if (!prefs) return <Skeleton className="h-48" aria-hidden="true" />

  const weekday = (i: number) => new Intl.DateTimeFormat(locale, { weekday: 'short' }).format(new Date(2024, 0, i + 1))
  const weight = prefs.week.reduce((sum, l) => sum + LEVEL_W[l], 0) || 1
  const perNormalDay = Math.round((prefs.weekly_hours * 60) / weight)
  // Scelte avanzate diverse dal default (quelle che il preset imposta non contano).
  const advanced = [prefs.max_subjects !== 2, prefs.multi_exam_mode !== 'focus', prefs.recall_share !== 'standard', !prefs.weekly_cumulative,
    prefs.final_phase !== 'auto', prefs.rest_before_exam, prefs.notify_level !== 'normal'].filter(Boolean).length

  return (
    <div className="flex flex-col gap-5">
      <Field>
        <FieldLabel>{t('roadmap.prefs.preset')}</FieldLabel>
        <Segmented label={t('roadmap.prefs.preset')} value={prefs.preset === 'custom' ? 'custom' : prefs.preset}
          onChange={(preset) => preset !== 'custom' && update({ preset, ...PRESETS[preset] }, false)}
          options={[...(['relaxed', 'balanced', 'intense'] as const).map((v) => ({ value: v, label: t(`roadmap.preset.${v}`) })),
            ...(prefs.preset === 'custom' ? [{ value: 'custom' as const, label: t('roadmap.preset.custom') }] : [])]} />
      </Field>

      <Field>
        <FieldLabel htmlFor="prefs-hours">{t('roadmap.prefs.hours')}</FieldLabel>
        <InputGroup className="w-36">
          <InputGroupInput id="prefs-hours" className="font-mono tabular-nums" type="number" inputMode="decimal" min={1} max={80} step={0.5} value={hours}
            onChange={(e) => setHours(e.target.value)}
            onBlur={() => { const v = Number(hours); if (v >= 1 && v <= 80 && v !== prefs.weekly_hours) update({ weekly_hours: v }); else setHours(String(prefs.weekly_hours)) }} />
          <InputGroupAddon align="inline-end"><InputGroupText>h</InputGroupText></InputGroupAddon>
        </InputGroup>
        <FieldDescription>{t('roadmap.prefs.hoursHint', { minutes: formatMinutes(perNormalDay) })}</FieldDescription>
      </Field>

      <FieldSet className="gap-2">
        <FieldLegend variant="label">{t('roadmap.prefs.week')}</FieldLegend>
        <div className="grid grid-cols-7 gap-1.5">
          {prefs.week.map((level, i) => (
            <div key={i} className="flex flex-col items-center gap-1">
              <span className="text-xs text-muted-foreground" id={`wd-${i}`}>{weekday(i)}</span>
              <NativeSelect aria-labelledby={`wd-${i}`} className="w-full px-1 text-center text-xs" value={level}
                onChange={(e) => update({ week: prefs.week.map((l, j) => (j === i ? e.target.value as DayLevel : l)) })}>
                {LEVELS.map((l) => <NativeSelectOption key={l} value={l}>{t(`roadmap.level.${l}`)}</NativeSelectOption>)}
              </NativeSelect>
            </div>
          ))}
        </div>
        <FieldDescription>{t('roadmap.prefs.weekHint')}</FieldDescription>
      </FieldSet>

      <Field>
        <FieldLabel>{t('roadmap.prefs.block')}</FieldLabel>
        <Segmented label={t('roadmap.prefs.block')} value={String(prefs.block)} onChange={(v) => update({ block: Number(v) as StudyPrefs['block'] })}
          options={['25', '50', '90'].map((v) => ({ value: v, label: `${v} min` }))} />
      </Field>

      <Field>
        <FieldLabel>{t('roadmap.prefs.focus')}</FieldLabel>
        <Segmented label={t('roadmap.prefs.focus')} value={String(prefs.focus_days)} onChange={(v) => update({ focus_days: Number(v) })}
          options={['0', '2', '3', '4', '5'].map((v) => ({ value: v, label: v === '0' ? t('roadmap.prefs.focusNone') : t('roadmap.prefs.focusN', { count: v }) }))} />
        <FieldDescription>{t('roadmap.prefs.focusHint')}</FieldDescription>
      </Field>

      <Collapsible>
        <CollapsibleTrigger asChild>
          <Button variant="ghost" size="sm" className="group/adv -ml-2 w-fit text-muted-foreground">
            <ChevronRight data-icon="inline-start" className="transition-transform group-data-[state=open]/adv:rotate-90" aria-hidden="true" />
            {t('roadmap.prefs.advanced')}{advanced > 0 && ` · ${t('roadmap.prefs.customized', { count: advanced })}`}
          </Button>
        </CollapsibleTrigger>
        <CollapsibleContent className="flex flex-col gap-5 pt-3">
          <Field>
            <FieldLabel>{t('roadmap.prefs.recall')}</FieldLabel>
            <Segmented label={t('roadmap.prefs.recall')} value={prefs.recall_share} onChange={(recall_share) => update({ recall_share })}
              options={(['light', 'standard', 'intense'] as const).map((v) => ({ value: v, label: t(`roadmap.recall.${v}`) }))} />
            <FieldDescription>{t('roadmap.prefs.recallHint')}</FieldDescription>
          </Field>
          <Field>
            <FieldLabel>{t('roadmap.prefs.subjects')}</FieldLabel>
            <Segmented label={t('roadmap.prefs.subjects')} value={String(prefs.max_subjects)} onChange={(v) => update({ max_subjects: Number(v) as 1 | 2 })}
              options={[{ value: '1', label: t('roadmap.prefs.subjects1') }, { value: '2', label: t('roadmap.prefs.subjects2') }]} />
          </Field>
          <Field>
            <FieldLabel>{t('roadmap.prefs.multi')}</FieldLabel>
            <Segmented label={t('roadmap.prefs.multi')} value={prefs.multi_exam_mode} onChange={(multi_exam_mode) => update({ multi_exam_mode })}
              options={(['focus', 'parallel'] as const).map((v) => ({ value: v, label: t(`roadmap.multi.${v}`) }))} />
            <FieldDescription>{t('roadmap.prefs.multiHint')}</FieldDescription>
          </Field>
          <Field>
            <FieldLabel>{t('roadmap.prefs.final')}</FieldLabel>
            <Segmented label={t('roadmap.prefs.final')} value={prefs.final_phase} onChange={(final_phase) => update({ final_phase })}
              options={(['short', 'auto', 'long'] as const).map((v) => ({ value: v, label: t(`roadmap.final.${v}`) }))} />
          </Field>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field>
              <FieldLabel htmlFor="prefs-jolly">{t('roadmap.prefs.jolly')}</FieldLabel>
              <NativeSelect id="prefs-jolly" value={prefs.jolly_per_week} onChange={(e) => update({ jolly_per_week: Number(e.target.value) })}>
                {[0, 1, 2].map((n) => <NativeSelectOption key={n} value={n}>{n}</NativeSelectOption>)}
              </NativeSelect>
              <FieldDescription>{t('roadmap.prefs.jollyHint')}</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="prefs-buffer">{t('roadmap.prefs.buffer')}</FieldLabel>
              <NativeSelect id="prefs-buffer" value={prefs.buffer_pct} onChange={(e) => update({ buffer_pct: Number(e.target.value) })}>
                {[10, 15, 20, 25].map((n) => <NativeSelectOption key={n} value={n}>{n}%</NativeSelectOption>)}
              </NativeSelect>
              <FieldDescription>{t('roadmap.prefs.bufferHint')}</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="prefs-max">{t('roadmap.prefs.dailyMax')}</FieldLabel>
              <NativeSelect id="prefs-max" value={prefs.daily_max_minutes} onChange={(e) => update({ daily_max_minutes: Number(e.target.value) })}>
                {[120, 180, 240, 300, 360, 480].map((n) => <NativeSelectOption key={n} value={n}>{formatMinutes(n)}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
            <Field>
              <FieldLabel htmlFor="prefs-cumday">{t('roadmap.prefs.cumulativeDay')}</FieldLabel>
              <NativeSelect id="prefs-cumday" value={prefs.cumulative_day} disabled={!prefs.weekly_cumulative} onChange={(e) => update({ cumulative_day: Number(e.target.value) })}>
                {[1, 2, 3, 4, 5, 6, 7].map((d) => <NativeSelectOption key={d} value={d}>{weekday(d - 1)}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
          </div>
          <Field orientation="horizontal" className="justify-between rounded-lg border p-3">
            <FieldLabel htmlFor="prefs-cumulative" className="font-normal">{t('roadmap.prefs.cumulative')}</FieldLabel>
            <Switch id="prefs-cumulative" checked={prefs.weekly_cumulative} onCheckedChange={(weekly_cumulative) => update({ weekly_cumulative })} />
          </Field>
          <Field orientation="horizontal" className="justify-between rounded-lg border p-3">
            <FieldLabel htmlFor="prefs-rest" className="font-normal">{t('roadmap.prefs.restBefore')}</FieldLabel>
            <Switch id="prefs-rest" checked={prefs.rest_before_exam} onCheckedChange={(rest_before_exam) => update({ rest_before_exam })} />
          </Field>
          <Field>
            <FieldLabel>{t('roadmap.prefs.notify')}</FieldLabel>
            <Segmented label={t('roadmap.prefs.notify')} value={prefs.notify_level} onChange={(notify_level) => update({ notify_level })}
              options={(['low', 'normal', 'high'] as const).map((v) => ({ value: v, label: t(`roadmap.notify.${v}`) }))} />
          </Field>
        </CollapsibleContent>
      </Collapsible>
      {error && prefs && <p className="text-sm text-destructive" role="alert">{error}</p>}
      <p className="text-xs text-muted-foreground" role="status">{saved ? t('roadmap.prefs.saved') : ' '}</p>
    </div>
  )
}

export default RoadmapPrefs
