import type { SessionKind } from '../../services/sessionService'
import type { PlanLink } from '../../utils/roadmap'

export interface StudySessionConfig {
  focusMinutes: number
  breakMinutes: number
  /** Assenti nelle sessioni create prima della pausa lunga: vedi `LONG_BREAK_DEFAULTS`. */
  longBreakMinutes?: number
  blocksBeforeLongBreak?: number
  /** Obiettivo della seduta (prima si chiamava `notes`: vedi `normalizeConfig`). */
  goal: string
  /** Voci della checklist scritte prima di partire. */
  checklist?: string[]
  subjectId: number | null
  topicId: number | null
  subject: string
  topic: string
  /** Tipo di attività salvato con ogni blocco; assente = studio. */
  kind?: SessionKind
  /** Task del Planner da cui è partita la sessione: a fine blocco si propone di chiuderlo. */
  taskId?: number | null
  taskTitle?: string
  /** Sessione partita dalla tabella di marcia: alla fine si chiede fin dove sei arrivato e cosa ricordavi. */
  plan?: PlanLink
}
