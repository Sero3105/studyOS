import type { StudySessionConfig } from '../components/timer/types'
import type { Translate } from '../i18n/translations'
import type { PlanSession, Segment, UnitRef } from '../services/planService'

/** Cosa ricorda il timer della sessione proposta: serve alla chiusura ("fin dove sei arrivato?", "ricordavi?"). */
export interface PlanLink {
  examId: number
  /** Materiale nuovo della sessione, nell'ordine: il primo è quello su cui si registra l'avanzamento. */
  units: UnitRef[]
  recall: { id: number; title: string }[]
}

const COUNT_KEYS = { pages: 'roadmap.count.pages', slides: 'roadmap.count.slides', exercises: 'roadmap.count.exercises', papers: 'roadmap.count.papers' } as const

/** "pp. 80–91", "12 slide", "3 esercizi"; senza misura, i minuti. */
export function amountText(u: UnitRef, t: Translate): string {
  if (u.unit === 'pages' && u.from !== undefined && u.to !== undefined) return u.from === u.to ? t('roadmap.page', { page: u.from }) : t('roadmap.pages', { from: u.from, to: u.to })
  if (u.unit && u.amount !== undefined) return t(COUNT_KEYS[u.unit], { count: u.amount })
  return `~${u.minutes ?? 0}′`
}

const titles = (units: UnitRef[]) => units.map((u) => u.title).join(', ')

/** Una riga per segmento: diventa la checklist della seduta nel timer. */
export function segmentText(seg: Segment, t: Translate): string {
  const minutes = `${seg.minutes}′`
  switch (seg.kind) {
    case 'recall': return t('roadmap.seg.recall', { units: titles(seg.units), minutes })
    case 'new':
    case 'exercises': return seg.units.map((u) => `${u.title} · ${amountText(u, t)}`).join(' → ')
    case 'self_test': return t('roadmap.seg.selfTest', { minutes })
    case 'oral_sim': return t('roadmap.seg.oralSim', { units: titles(seg.units), minutes })
    case 'mock_exam': return t('roadmap.seg.mockExam', { units: titles(seg.units), minutes })
    case 'mixed': return t('roadmap.seg.mixed', { units: titles(seg.units), minutes })
  }
}

const BREAKS: Record<number, number> = { 25: 5, 50: 10, 90: 15 }

/** Sessione proposta → timer già impostato: blocchi della durata scelta, segmenti come checklist, una materia sola. */
export function timerConfig(session: PlanSession, subject: string, block: number, t: Translate): StudySessionConfig {
  const units = session.segments.filter((s) => s.kind === 'new' || s.kind === 'exercises').flatMap((s) => s.units)
  const recall = session.segments.filter((s) => s.kind === 'recall').flatMap((s) => s.units.map(({ id, title }) => ({ id, title })))
  const main = units[0] ?? session.segments.flatMap((s) => s.units)[0]
  const kind = session.segments.some((s) => s.kind === 'new') ? 'study' : units.length ? 'exercises' : 'review'
  return {
    focusMinutes: Math.min(block, Math.max(5, session.minutes)), breakMinutes: BREAKS[block] ?? 5,
    goal: units.length ? units.map((u) => `${u.title} · ${amountText(u, t)}`).join(' → ') : session.exam,
    checklist: session.segments.map((s) => segmentText(s, t)),
    subjectId: session.subject_id, topicId: main?.id ?? null, subject, topic: main?.title ?? '',
    kind, plan: { examId: session.exam_id, units, recall },
  }
}

/** Quanto materiale è stato fatto, dal valore scritto nella chiusura: mai oltre la fine dell'unità. */
export function progressAmount(u: UnitRef, value: number): number {
  const left = u.size !== undefined && u.done_before !== undefined ? u.size - u.done_before : Infinity
  return Math.max(0, Math.min(value, left))
}
