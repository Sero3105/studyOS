import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { Field, FieldLabel } from '../ui/field'
import { Input } from '../ui/input'
import { NativeSelect, NativeSelectOption } from '../ui/native-select'
import { Popover, PopoverContent, PopoverTrigger } from '../ui/popover'
import Segmented from '../ui/Segmented'
import type { SizeUnit, Topic, TopicKind, TopicPatch } from '../../services/subjectService'
import { useLanguage } from '../../i18n/useLanguage'

const KINDS: TopicKind[] = ['theory', 'exercises', 'past_exam', 'lab', 'other']
const UNITS: SizeUnit[] = ['pages', 'slides', 'exercises', 'papers', 'minutes']

/**
 * Materiale di un argomento per la tabella di marcia: tipo, quanto (pagine, slide, esercizi, temi, minuti), da che pagina,
 * quanto conta e se leggerlo veloce o saltarlo; più lo spostamento nell'ordine del corso. Il badge mostra l'avanzamento.
 */
function TopicMaterial({ topic, onChange, onMove, first, last }: {
  topic: Topic
  onChange: (patch: TopicPatch) => void
  onMove: (direction: -1 | 1) => void
  first: boolean
  last: boolean
}) {
  const { t } = useLanguage()
  const [size, setSize] = useState(topic.size?.toString() ?? '')
  const [from, setFrom] = useState(topic.page_from?.toString() ?? '')
  const unit = topic.size_unit ?? (topic.kind === 'exercises' ? 'exercises' : topic.kind === 'past_exam' ? 'papers' : 'pages')
  const done = topic.size ? Math.round(topic.size * topic.progress) : 0
  const label = topic.size
    ? (topic.progress > 0 && topic.progress < 1 ? `${done}/` : '') + t(`roadmap.short.${unit}`, { count: Math.round(topic.size) })
    : t('roadmap.material.titleOnly')

  const saveSize = () => {
    const value = Number(size.replace(',', '.'))
    if (!size.trim()) { if (topic.size !== null) onChange({ clear_size: true }); return }
    if (value > 0 && value !== topic.size) onChange({ size: value, size_unit: unit })
  }
  const saveFrom = () => {
    const value = Number(from)
    if (from.trim() && value >= 0 && value !== topic.page_from) onChange({ page_from: value })
  }

  const enterSaves = (e: KeyboardEvent<HTMLInputElement>) => { if (e.key === 'Enter') e.currentTarget.blur() }

  return (
    <Popover onOpenChange={(open) => { if (!open) { saveSize(); saveFrom() } }}>
      <PopoverTrigger asChild>
        <Badge asChild variant="outline" className={cn('h-7 min-w-20 justify-center font-mono tabular-nums', topic.mode !== 'full' && 'border-dashed text-muted-foreground', topic.importance === 'core' && 'border-primary/50')}>
          <button type="button" aria-label={t('roadmap.material.label', { title: topic.title, value: label })} title={t('roadmap.material.hint')}>
            {label}
          </button>
        </Badge>
      </PopoverTrigger>
      <PopoverContent className="flex w-80 flex-col gap-3" align="end">
        <p className="text-sm font-medium break-words">{topic.title}</p>
        <Field>
          <FieldLabel htmlFor={`kind-${topic.id}`}>{t('roadmap.material.kind')}</FieldLabel>
          <NativeSelect id={`kind-${topic.id}`} value={topic.kind} onChange={(e) => onChange({ kind: e.target.value as TopicKind })}>
            {KINDS.map((k) => <NativeSelectOption key={k} value={k}>{t(`roadmap.kind.${k}`)}</NativeSelectOption>)}
          </NativeSelect>
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field>
            <FieldLabel htmlFor={`size-${topic.id}`}>{t('roadmap.material.size')}</FieldLabel>
            <Input id={`size-${topic.id}`} className="font-mono" type="number" inputMode="decimal" min={0} step="any" value={size}
              placeholder={t('roadmap.material.titleOnly')} onChange={(e) => setSize(e.target.value)} onBlur={saveSize} onKeyDown={enterSaves} />
          </Field>
          <Field>
            <FieldLabel htmlFor={`unit-${topic.id}`}>{t('roadmap.material.unit')}</FieldLabel>
            <NativeSelect id={`unit-${topic.id}`} value={unit} onChange={(e) => topic.size && onChange({ size: topic.size, size_unit: e.target.value as SizeUnit })} disabled={!topic.size}>
              {UNITS.map((u) => <NativeSelectOption key={u} value={u}>{t(`roadmap.unit.${u}`)}</NativeSelectOption>)}
            </NativeSelect>
          </Field>
        </div>
        {unit === 'pages' && topic.size !== null && (
          <Field>
            <FieldLabel htmlFor={`from-${topic.id}`}>{t('roadmap.material.from')}</FieldLabel>
            <Input id={`from-${topic.id}`} className="font-mono" type="number" inputMode="numeric" min={0} value={from} onChange={(e) => setFrom(e.target.value)} onBlur={saveFrom} onKeyDown={enterSaves} />
          </Field>
        )}
        <Field>
          <FieldLabel>{t('roadmap.material.importance')}</FieldLabel>
          <Segmented label={t('roadmap.material.importance')} value={topic.importance} onChange={(importance) => onChange({ importance })}
            options={(['core', 'normal', 'extra'] as const).map((v) => ({ value: v, label: t(`roadmap.importance.${v}`) }))} />
        </Field>
        <Field>
          <FieldLabel>{t('roadmap.material.mode')}</FieldLabel>
          <Segmented label={t('roadmap.material.mode')} value={topic.mode} onChange={(mode) => onChange({ mode })}
            options={(['full', 'light', 'skip'] as const).map((v) => ({ value: v, label: t(`roadmap.mode.${v}`) }))} />
        </Field>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={first} onClick={() => onMove(-1)}><ArrowUp data-icon="inline-start" aria-hidden="true" />{t('roadmap.material.up')}</Button>
          <Button variant="outline" size="sm" disabled={last} onClick={() => onMove(1)}><ArrowDown data-icon="inline-start" aria-hidden="true" />{t('roadmap.material.down')}</Button>
        </div>
      </PopoverContent>
    </Popover>
  )
}

export default TopicMaterial
