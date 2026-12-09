import { test } from 'node:test'
import assert from 'node:assert/strict'

import { amountText, progressAmount, segmentText, timerConfig } from '../src/utils/roadmap.ts'
import type { PlanSession } from '../src/services/planService.ts'

const t = ((key: string, params?: Record<string, string | number>) => `${key}${params ? JSON.stringify(params) : ''}`) as never

const session: PlanSession = {
  exam_id: 3, subject_id: 7, exam: 'Basi di dati', phase: 'first', minutes: 90,
  segments: [
    { kind: 'recall', minutes: 18, units: [{ id: 1, title: 'Cap. 1' }, { id: 2, title: 'Cap. 2' }] },
    { kind: 'new', minutes: 67, units: [{ id: 3, title: 'Cap. 3', unit: 'pages', amount: 11, from: 41, to: 51, done_before: 0, size: 25 }] },
    { kind: 'self_test', minutes: 5, units: [] },
  ],
}

test('amounts read in the student units', () => {
  assert.equal(amountText({ id: 1, title: 'x', unit: 'pages', amount: 11, from: 41, to: 51 }, t), 'roadmap.pages{"from":41,"to":51}')
  assert.equal(amountText({ id: 1, title: 'x', unit: 'exercises', amount: 4 }, t), 'roadmap.count.exercises{"count":4}')
  assert.equal(amountText({ id: 1, title: 'x', minutes: 60 }, t), '~60′')
})

test('a proposed session becomes a ready timer, one subject, segments as checklist', () => {
  const config = timerConfig(session, 'Basi di dati', 50, t)
  assert.equal(config.focusMinutes, 50)
  assert.equal(config.breakMinutes, 10)
  assert.equal(config.topicId, 3) // l'avanzamento si registra sul materiale nuovo
  assert.equal(config.kind, 'study')
  assert.equal(config.checklist?.length, 3)
  assert.match(config.checklist![0], /roadmap.seg.recall/)
  assert.deepEqual(config.plan?.recall.map((r) => r.id), [1, 2])
  // Sessione corta: un blocco solo, della sua durata.
  assert.equal(timerConfig({ ...session, minutes: 25 }, 'x', 50, t).focusMinutes, 25)
  // Solo richiamo: è un ripasso.
  assert.equal(timerConfig({ ...session, segments: [session.segments[0]] }, 'x', 25, t).kind, 'review')
  assert.match(segmentText(session.segments[1], t), /^Cap\. 3 · roadmap\.pages/)
})

test('progress never goes past the end of the unit', () => {
  const unit = session.segments[1].units[0]
  assert.equal(progressAmount(unit, 11), 11)
  assert.equal(progressAmount(unit, 40), 25)
  assert.equal(progressAmount({ id: 1, title: 'x' }, 5), 5)
  assert.equal(progressAmount(unit, -3), 0)
})
