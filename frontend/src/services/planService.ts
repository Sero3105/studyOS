import { apiRequest } from './apiClient'
import type { Exam } from './examService'
import type { Topic } from './subjectService'

/** Tabella di marcia (backend services/study_plan.py): niente task datati, si ricalcola a ogni apertura. */
export type DayLevel = 'off' | 'light' | 'normal' | 'full'
export interface StudyPrefs {
  preset: 'relaxed' | 'balanced' | 'intense' | 'custom'
  weekly_hours: number
  week: DayLevel[] // lunedì..domenica
  minutes_override: (number | null)[]
  days_off: string[]
  block: 25 | 50 | 90
  max_subjects: 1 | 2
  multi_exam_mode: 'focus' | 'parallel'
  focus_days: number
  recall_share: 'light' | 'standard' | 'intense'
  weekly_cumulative: boolean
  cumulative_day: number // 1 = lunedì
  final_phase: 'auto' | 'short' | 'long'
  rest_before_exam: boolean
  jolly_per_week: number
  buffer_pct: number
  daily_max_minutes: number
  notify_level: 'low' | 'normal' | 'high'
  pace_override: Record<string, number>
}

/** Un pezzo di materiale in una sessione: "pp. 80–91 · Cap. 4" o "3 esercizi". */
export interface UnitRef {
  id: number; title: string; kind?: string; minutes?: number
  unit?: 'pages' | 'slides' | 'exercises' | 'papers'; amount?: number; done_before?: number; size?: number
  from?: number; to?: number; finishes?: boolean; weak?: boolean
}
export type SegmentKind = 'recall' | 'new' | 'exercises' | 'self_test' | 'oral_sim' | 'mock_exam' | 'mixed'
export interface Segment { kind: SegmentKind; minutes: number; units: UnitRef[] }
export interface PlanSession { exam_id: number; subject_id: number; exam: string; phase: 'first' | 'final'; minutes: number; segments: Segment[] }
export type AlternativeKind = 'minimal' | 'more' | 'other' | 'maintenance' | 'recall'
export interface Reason { code: 'quota' | 'final_phase' | 'focus_days' | 'cumulative' | 'ahead' | 'done_today'; exam?: string; minutes?: number; days_left?: number }
export interface DayPlan {
  date: string; available: number; block: number; rest?: boolean
  recommended: PlanSession[]; alternatives: { kind: AlternativeKind; sessions: PlanSession[] }[]; reasons: Reason[]
}
export interface WeekRange { from: UnitRef | null; to: UnitRef | null }
export interface RoadmapExam {
  exam_id: number; title: string; subject_id: number; date: string; phase: 'first' | 'final'
  zone: 'ok' | 'tight' | 'risk'; feasible: 'green' | 'yellow' | 'red'
  t50: string | null; p80: string | null; first_pass_end: string; final_start: string; ahead_days: number | null
  buffer_minutes: number; buffer_used: number; work_left: number; units_left: number; units_total: number
  week: { target: number; min: number; done: number; range: WeekRange | null }
  pace: number; pace_n: number; initial_estimate: boolean; minutes_per_page: number
}
export type Notice =
  | { code: 'redistributed'; exam: string; minutes: number }
  | { code: 'jolly'; used: number; of: number }
  | { code: 'tight'; exam: string; t50: string | null; date: string }
  | { code: 'target_changed'; exam: string; from: number; to: number }
export interface DecisionOption {
  key: string; recommended?: boolean
  minutes?: number; weekly_hours?: number; weekday?: number; final_days?: number; final_days_after?: number
  hours?: number; units?: { id: number; title: string; mode: string }[]; date?: string; mode?: string
}
export interface Decision {
  kind: 'infeasible' | 'stuck'; exam_id: number; exam: string; deficit_minutes?: number
  unit?: { id: number; title: string }; options: DecisionOption[]
}
export interface Roadmap { today: string; rho: number[]; day: DayPlan; exams: RoadmapExam[]; notices: Notice[]; decision: Decision | null }

export interface ExamPlanPayload { plan_start?: string; exam_type?: 'oral' | 'written' | 'written_oral'; priority?: number; alt_dates?: string[]; final_days?: number; clear_final_days?: boolean }
export interface ProgressPayload { topic_id?: number | null; amount?: number | null; done?: boolean; recall?: { topic_id: number; rating: 'good' | 'so_so' | 'no' }[] }
export interface ProgressResult { topics: Topic[]; difficulty_hint: { topic_id: number; title: string; difficulty: 1 | 3 } | null }

export const getPlanPrefs = () => apiRequest<StudyPrefs>('/plan/prefs')
export const savePlanPrefs = (prefs: StudyPrefs) => apiRequest<StudyPrefs>('/plan/prefs', { method: 'PUT', body: JSON.stringify(prefs) })
export const getRoadmap = (minutes?: number | null, energy?: 'low' | null) => {
  const query = new URLSearchParams()
  if (minutes != null) query.set('minutes', String(minutes))
  if (energy) query.set('energy', energy)
  const qs = query.toString()
  return apiRequest<Roadmap>(`/plan/today${qs ? `?${qs}` : ''}`)
}
/** Previsione per il calendario: capitoli (prima passata) o fase finale, giorno per giorno. Si ricalcola sempre. */
export interface ForecastItem { exam_id: number; subject_id: number; exam: string; phase: 'first' | 'final'; minutes: number; units: UnitRef[] }
export interface ForecastDay { date: string; items: ForecastItem[] }
export const getForecast = (days = 60) => apiRequest<ForecastDay[]>(`/plan/forecast?days=${days}`)
export const startExamPlan = (id: number, payload: ExamPlanPayload) => apiRequest<Exam>(`/plan/exams/${id}`, { method: 'PUT', body: JSON.stringify(payload) })
export const stopExamPlan = (id: number) => apiRequest<void>(`/plan/exams/${id}`, { method: 'DELETE' })
export const logProgress = (payload: ProgressPayload) => apiRequest<ProgressResult>('/plan/progress', { method: 'POST', body: JSON.stringify(payload) })
export const decide = (examId: number, option: string) => apiRequest<Roadmap>('/plan/decide', { method: 'POST', body: JSON.stringify({ exam_id: examId, option }) })
