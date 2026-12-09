import { useState } from 'react'
import { Check, Frown, Meh, Minus, Plus, Smile } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'
import { Button } from '../ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card'
import { Checkbox } from '../ui/checkbox'
import { Input } from '../ui/input'
import { Label } from '../ui/label'
import { Spinner } from '../ui/spinner'
import { ToggleGroup, ToggleGroupItem } from '../ui/toggle-group'
import { logProgress } from '../../services/planService'
import type { ProgressResult, UnitRef } from '../../services/planService'
import { updateTopic } from '../../services/subjectService'
import { progressAmount } from '../../utils/roadmap'
import type { PlanLink } from '../../utils/roadmap'
import { errorMessage } from '../../utils/errors'
import { useLanguage } from '../../i18n/useLanguage'

type Rating = 'no' | 'so_so' | 'good'
const RATINGS: { value: Rating; icon: LucideIcon; tone: string }[] = [
  { value: 'no', icon: Frown, tone: 'data-[state=on]:border-warning/60 data-[state=on]:bg-warning/10 data-[state=on]:text-warning' },
  { value: 'so_so', icon: Meh, tone: 'data-[state=on]:border-info/60 data-[state=on]:bg-info/10 data-[state=on]:text-info' },
  { value: 'good', icon: Smile, tone: 'data-[state=on]:border-success/60 data-[state=on]:bg-success/10 data-[state=on]:text-success' },
]

const isPages = (u: UnitRef) => u.unit === 'pages' && u.from !== undefined && u.to !== undefined
// Valore proposto: la pagina d'arrivo prevista, oppure la quantità prevista.
const planned = (u: UnitRef) => (isPages(u) ? u.to! : u.amount ?? 0)
const reachesEnd = (u: UnitRef, value: number) =>
  u.size !== undefined && u.done_before !== undefined && u.done_before + progressAmount(u, isPages(u) ? value - u.from! + 1 : value) >= u.size - 1e-6

/**
 * Chiusura della sessione della tabella di marcia, già compilata col previsto: si corregge solo se serve.
 * Fin dove sei arrivato (pagina o quantità), capitolo finito, e "ricordavi?" per i capitoli richiamati. Poi "Salva e chiudi".
 */
function RoadmapClose({ plan, onClose }: { plan: PlanLink; onClose: () => void }) {
  const { t } = useLanguage()
  const [values, setValues] = useState<number[]>(plan.units.map(planned))
  const [done, setDone] = useState<boolean[]>(plan.units.map((u) => !!u.finishes))
  const [ratings, setRatings] = useState<Record<number, Rating>>({})
  const [busy, setBusy] = useState(false)
  const [hint, setHint] = useState<ProgressResult['difficulty_hint']>(null)
  // Capitoli già registrati: un nuovo tentativo dopo un errore non li somma due volte.
  const [sent, setSent] = useState<number[]>([])

  const setValue = (i: number, value: number) => {
    const u = plan.units[i]
    setValues((v) => v.map((x, j) => (j === i ? value : x)))
    if (u.size !== undefined) setDone((d) => d.map((x, j) => (j === i ? reachesEnd(u, value) : x)))
  }

  const save = async () => {
    setBusy(true)
    try {
      const recall = Object.entries(ratings).map(([id, rating]) => ({ topic_id: Number(id), rating }))
      let found: ProgressResult['difficulty_hint'] = null
      // Una chiamata per capitolo nuovo; i richiami viaggiano con la prima.
      const done_ = [...sent]
      for (const [i, u] of plan.units.entries()) {
        if (done_.includes(u.id)) continue
        const value = values[i]
        const amount = u.unit ? progressAmount(u, isPages(u) ? value - u.from! + 1 : value) : null
        const result = await logProgress({ topic_id: u.id, amount, done: done[i], recall: done_.length === 0 ? recall : [] })
        done_.push(u.id); setSent([...done_])
        found ??= result.difficulty_hint
      }
      if (plan.units.length === 0 && recall.length && !done_.includes(0)) { await logProgress({ recall }); setSent([0]) }
      toast.success(t('roadmap.close.saved'))
      if (found) setHint(found)
      else onClose()
    } catch (e) {
      toast.error(errorMessage(e, t('roadmap.close.error')))
    } finally { setBusy(false) }
  }

  const acceptHint = async () => {
    if (hint) {
      try { await updateTopic(hint.topic_id, { difficulty: hint.difficulty }) }
      catch (e) { toast.error(errorMessage(e, t('subjects.updateTopicError'))); return }
    }
    onClose()
  }

  if (hint) {
    return (
      <Card className="ring-1 ring-primary/20">
        <CardContent className="flex flex-col gap-3">
          <p className="flex items-center gap-2 text-sm font-medium text-success"><Check className="size-4 [stroke-dasharray:24] animate-[check-draw_300ms_ease-out]" aria-hidden="true" />{t('roadmap.close.saved')}</p>
          <p className="text-sm text-pretty">{t(hint.difficulty === 3 ? 'roadmap.close.hintHard' : 'roadmap.close.hintEasy', { title: hint.title })}</p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void acceptHint()}>{t('roadmap.close.hintYes')}</Button>
            <Button variant="ghost" onClick={onClose}>{t('roadmap.close.hintNo')}</Button>
          </div>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card className="ring-1 ring-primary/20">
      <CardHeader><CardTitle><h2 className="text-base">{t('roadmap.close.title')}</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-5">
        {plan.units.map((u, i) => (
          <div key={u.id} className="flex flex-col gap-2">
            <Label htmlFor={`reach-${u.id}`} className="text-sm font-medium break-words">
              {isPages(u) ? t('roadmap.close.reachedPage', { title: u.title }) : u.unit ? t('roadmap.close.reachedCount', { title: u.title }) : u.title}
            </Label>
            {u.unit && (
              <div className="flex items-center gap-2">
                <Button variant="outline" size="icon" onClick={() => setValue(i, Math.max(isPages(u) ? u.from! - 1 : 0, values[i] - 1))} aria-label={t('roadmap.close.less')}><Minus aria-hidden="true" /></Button>
                <Input id={`reach-${u.id}`} className="w-24 text-center font-mono text-base tabular-nums" type="number" inputMode="numeric" min={0}
                  value={values[i]} onChange={(e) => setValue(i, Number(e.target.value) || 0)} />
                <Button variant="outline" size="icon" onClick={() => setValue(i, values[i] + 1)} aria-label={t('roadmap.close.more')}><Plus aria-hidden="true" /></Button>
                {isPages(u) && <span className="text-xs text-muted-foreground">{t('roadmap.close.plannedPage', { page: u.to! })}</span>}
              </div>
            )}
            <div className="flex items-center gap-2">
              <Checkbox id={`done-${u.id}`} checked={done[i]} onCheckedChange={(v) => setDone((d) => d.map((x, j) => (j === i ? v === true : x)))} />
              <Label htmlFor={`done-${u.id}`} className="font-normal">{t('roadmap.close.finished')}</Label>
            </div>
          </div>
        ))}

        {plan.recall.length > 0 && (
          <div className="flex flex-col gap-3">
            <div className="flex flex-col gap-0.5">
              <h3 className="text-sm font-medium">{t('roadmap.close.recallTitle')}</h3>
              <p className="text-xs text-muted-foreground">{t('roadmap.close.recallHint')}</p>
            </div>
            {plan.recall.map((r) => (
              <div key={r.id} className="flex flex-col gap-1.5">
                <span className="text-sm break-words" id={`recall-${r.id}`}>{r.title}</span>
                <ToggleGroup type="single" variant="outline" spacing={2} aria-labelledby={`recall-${r.id}`} className="w-full [&>*]:flex-1"
                  value={ratings[r.id] ?? ''} onValueChange={(v) => v && setRatings((x) => ({ ...x, [r.id]: v as Rating }))}>
                  {RATINGS.map(({ value, icon: Icon, tone }) => (
                    <ToggleGroupItem key={value} value={value} className={cn('h-11 gap-1.5 md:h-11', tone)}><Icon aria-hidden="true" />{t(`roadmap.rating.${value}`)}</ToggleGroupItem>
                  ))}
                </ToggleGroup>
              </div>
            ))}
          </div>
        )}

        <Button size="lg" className="w-full" disabled={busy} onClick={() => void save()}>
          {busy ? <Spinner data-icon="inline-start" /> : <Check data-icon="inline-start" aria-hidden="true" />}{t('roadmap.close.save')}
        </Button>
      </CardContent>
    </Card>
  )
}

export default RoadmapClose
