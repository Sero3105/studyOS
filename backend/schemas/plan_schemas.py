"""Tabella di marcia: preferenze dello studente, richieste e risposte (vedi services/study_plan.py)."""
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, Field, field_serializer

Level = Literal['off', 'light', 'normal', 'full']

# Preset: impostano solo i default; toccare un campo rende le preferenze "personalizzate".
PRESETS = {
    'relaxed': {'weekly_hours': 10, 'daily_max_minutes': 180, 'jolly_per_week': 2, 'buffer_pct': 20, 'block': 25},
    'balanced': {'weekly_hours': 15, 'daily_max_minutes': 240, 'jolly_per_week': 1, 'buffer_pct': 15, 'block': 50},
    'intense': {'weekly_hours': 23, 'daily_max_minutes': 360, 'jolly_per_week': 1, 'buffer_pct': 10, 'block': 50},
}


class StudyPrefs(BaseModel):
    """Base: preset, ore a settimana, livello di ogni giorno, giorni liberi, durata del blocco. Il resto è avanzato."""
    preset: Literal['relaxed', 'balanced', 'intense', 'custom'] = 'balanced'
    weekly_hours: float = Field(default=15, gt=0, le=80)
    week: list[Level] = Field(default=['normal'] * 6 + ['off'], min_length=7, max_length=7)  # lunedì..domenica
    minutes_override: list[Annotated[int, Field(ge=0, le=900)] | None] = Field(default=[None] * 7, min_length=7, max_length=7)
    days_off: list[date] = Field(default=[], max_length=120)
    block: Literal[25, 50, 90] = 50
    max_subjects: Literal[1, 2] = 2
    multi_exam_mode: Literal['focus', 'parallel'] = 'focus'
    focus_days: int = Field(default=3, ge=0, le=7)  # giorni di studio prima di ogni esame riservati a quella materia
    recall_share: Literal['light', 'standard', 'intense'] = 'standard'  # 10 / 20 / 30% della sessione per il richiamo
    weekly_cumulative: bool = True
    cumulative_day: int = Field(default=6, ge=1, le=7)  # sabato
    final_phase: Literal['auto', 'short', 'long'] = 'auto'
    rest_before_exam: bool = False
    jolly_per_week: int = Field(default=1, ge=0, le=2)
    buffer_pct: int = Field(default=15, ge=10, le=25)
    daily_max_minutes: int = Field(default=240, ge=30, le=900)
    notify_level: Literal['low', 'normal', 'high'] = 'normal'
    pace_override: dict[int, Annotated[float, Field(gt=0, le=60)]] = Field(default={}, max_length=50)  # materia → min/pagina

    @field_serializer('days_off')
    def iso(self, days): return [d.isoformat() for d in days]


class ExamPlanUpdate(BaseModel):
    """L'esame entra (o resta) nella tabella di marcia con questi dati."""
    plan_start: date | None = None  # vuoto = oggi
    exam_type: Literal['oral', 'written', 'written_oral'] | None = None
    priority: int | None = Field(default=None, ge=1, le=3)
    alt_dates: list[date] | None = Field(default=None, max_length=10)
    final_days: int | None = Field(default=None, ge=1, le=14)
    clear_final_days: bool = False  # torna alla fase finale automatica


class Rating(BaseModel):
    topic_id: int
    rating: Literal['good', 'so_so', 'no']


class ProgressLog(BaseModel):
    """Chiusura di una sessione: fin dove sei arrivato e com'è andato il richiamo."""
    topic_id: int | None = None
    amount: float | None = Field(default=None, ge=0, le=10000)  # pagine/slide/esercizi fatti oggi su quell'argomento
    done: bool = False  # prima passata dell'argomento finita
    recall: list[Rating] = Field(default=[], max_length=50)


class Decision(BaseModel):
    exam_id: int
    option: str = Field(min_length=1, max_length=40)  # chiave di un'opzione proposta, oppure 'dismiss'
