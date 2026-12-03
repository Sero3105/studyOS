import { test } from 'node:test'
import assert from 'node:assert/strict'

import { buildHeatmap, heatLevel, hourGrid, planVsActual, postponeByWeeks, studyQuality, weeklyReview, weeklyTotals } from '../src/utils/studyStats.ts'

test('heat levels', () => {
  assert.deepEqual([0, 10, 25, 26, 60, 61, 121].map(heatLevel), [0, 1, 1, 2, 2, 3, 4])
})

test('heatmap is Monday-aligned, sums the same day and stops at today', () => {
  // 2026-10-23 è un venerdì.
  const weeks = buildHeatmap([
    { studied_on: '2026-10-23', duration_minutes: 30, subject_id: null },
    { studied_on: '2026-10-23', duration_minutes: 40, subject_id: null },
  ], '2026-10-23', 2)
  assert.equal(weeks.length, 2)
  assert.equal(weeks[0][0].date, '2026-10-12')
  assert.equal(weeks[1].length, 5)
  assert.deepEqual(weeks[1][4], { date: '2026-10-23', minutes: 70, level: 3 })
})

test('plan vs actual counts only the window and the subject', () => {
  const rows = planVsActual(
    [{ id: 1, name: 'Analisi' }, { id: 2, name: 'Reti' }, { id: 3, name: 'Vuota' }],
    [
      { due_date: '2026-10-20', status: 'done', subject_id: 1 },
      { due_date: '2026-10-22', status: 'todo', subject_id: 1 },
      { due_date: '2026-11-30', status: 'todo', subject_id: 1 },
      { due_date: '2026-08-01', status: 'done', subject_id: 2 },
    ],
    [{ studied_on: '2026-10-21', duration_minutes: 50, subject_id: 2 }],
    '2026-10-23',
  )
  assert.deepEqual(rows, [
    { subjectId: 2, name: 'Reti', planned: 0, done: 0, minutes: 50 },
    { subjectId: 1, name: 'Analisi', planned: 2, done: 1, minutes: 0 },
  ])
})

test('hour grid splits a session across the hours it spans, in local time', () => {
  // Fine sessione alle 10:20 locali, 50 minuti: 30 nell'ora 9, 20 nell'ora 10.
  const end = new Date(2026, 9, 26, 10, 20) // lunedì
  const grid = hourGrid([{ created_at: end.toISOString().replace('Z', ''), duration_minutes: 50 }])
  // toISOString è UTC: togliendo la Z si simula il formato dell'API, che parseUtc rilegge come UTC.
  assert.equal(grid[0][9], 30)
  assert.equal(grid[0][10], 20)
  assert.equal(grid.flat().reduce((a, b) => a + b, 0), 50)
})

test('weekly review compares with last week and finds overdue tasks', () => {
  // 2026-10-29 è un giovedì: settimana 26 ottobre → 1 novembre.
  const tasks = [
    { id: 1, due_date: '2026-10-26', status: 'done', subject_id: 1 },
    { id: 2, due_date: '2026-10-27', status: 'todo', subject_id: 1 },
    { id: 3, due_date: '2026-10-31', status: 'todo', subject_id: null },
    { id: 4, due_date: '2026-10-10', status: 'todo', subject_id: null },
  ]
  const sessions = [
    { studied_on: '2026-10-27', duration_minutes: 40, subject_id: 1 },
    { studied_on: '2026-10-20', duration_minutes: 25, subject_id: 1 },
    { studied_on: '2026-10-21', duration_minutes: 30, subject_id: 2 },
    { studied_on: '2026-10-24', duration_minutes: 60, subject_id: 2 }, // sabato scorso: oltre i giorni di questa settimana, fuori dal confronto
  ]
  const r = weeklyReview(tasks, sessions, [{ id: 1, name: 'Analisi' }, { id: 2, name: 'Reti' }], '2026-10-29')
  assert.deepEqual([r.from, r.to, r.planned, r.done, r.skipped, r.minutes, r.previousMinutes], ['2026-10-26', '2026-11-01', 3, 1, 1, 40, 55])
  assert.deepEqual(r.bySubject.map((x) => [x.name, x.minutes, x.previous]), [['Analisi', 40, 25], ['Reti', 0, 30]])
  assert.deepEqual(r.overdue.map((t) => t.id), [2, 4])
  assert.equal(postponeByWeeks('2026-10-27', '2026-10-29'), '2026-11-03')
  assert.equal(postponeByWeeks('2026-10-10', '2026-10-29'), '2026-10-31')
})

test('weekly totals: last N weeks from monday, oldest first', () => {
  const s = (studied_on: string, duration_minutes: number) => ({ studied_on, duration_minutes })
  // 2026-11-16 è lunedì.
  const weeks = weeklyTotals([s('2026-11-16', 25), s('2026-11-15', 50), s('2026-11-09', 10), s('2026-08-01', 99)], '2026-11-18', 3)
  assert.deepEqual(weeks, [{ date: '2026-11-02', minutes: 0 }, { date: '2026-11-09', minutes: 60 }, { date: '2026-11-16', minutes: 25 }])
})

test('study quality: completion and distractions on timer blocks only, focus by length', () => {
  const b = (duration_minutes: number, focus: number | null, extra: object = {}) => ({
    duration_minutes, focus, created_at: '2026-11-16T10:00:00', sitting_id: 'x', partial: false, interruptions: null, ...extra,
  })
  const q = studyQuality([b(25, 3, { interruptions: 2 }), b(12, 1, { partial: true }), b(50, 2), b(90, 2, { sitting_id: null, partial: true })])
  assert.equal(q.blocks, 3)
  assert.equal(q.partial, 1)
  assert.equal(q.completion, 2 / 3)
  assert.equal(q.distractions, 2 / 3)
  assert.deepEqual(q.byLength, [{ key: 'short', count: 2, average: 2 }, { key: 'medium', count: 1, average: 2 }, { key: 'long', count: 1, average: 2 }])
  assert.equal(q.byBand.reduce((n, r) => n + r.count, 0), 4)
  assert.equal(studyQuality([]).completion, null)
})
