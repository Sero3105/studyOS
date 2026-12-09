from datetime import date, datetime
from enum import Enum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

def _trim(value):
    if value is None: return None
    value = str(value).strip()
    return value or None

# Palette fissa: il frontend mappa ogni nome su un token CSS, valido in tema chiaro e scuro.
class SubjectColor(str, Enum):
    YELLOW = 'yellow'; GREEN = 'green'; TEAL = 'teal'; BLUE = 'blue'
    VIOLET = 'violet'; PINK = 'pink'; RED = 'red'; ORANGE = 'orange'

class SubjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    color: SubjectColor | None = None
    @field_validator('name', mode='before')
    @classmethod
    def trim(cls, value): return _trim(value)

class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    color: SubjectColor | None = None
    @field_validator('name', mode='before')
    @classmethod
    def trim(cls, value): return _trim(value)
    @field_validator('name')
    @classmethod
    def not_null(cls, value):
        if value is None: raise ValueError('Field cannot be empty')
        return value

Kind = Literal['theory', 'exercises', 'past_exam', 'lab', 'other']
SizeUnit = Literal['pages', 'slides', 'exercises', 'papers', 'minutes']
Importance = Literal['core', 'normal', 'extra']
Mode = Literal['full', 'light', 'skip']

class TopicCreate(BaseModel):
    """Un argomento è un'unità della tabella di marcia: tipo, quanto materiale, quanto conta per l'esame."""
    title: str = Field(min_length=1, max_length=200)
    kind: Kind = 'theory'
    size: float | None = Field(default=None, gt=0, le=5000)
    size_unit: SizeUnit | None = None
    page_from: int | None = Field(default=None, ge=0, le=100000)
    importance: Importance = 'normal'
    difficulty: int = Field(default=2, ge=1, le=3)
    @field_validator('title', mode='before')
    @classmethod
    def trim(cls, value): return _trim(value)

class TopicImport(BaseModel):
    """Indice incollato: una riga per argomento (es. "Cap. 3 Normalizzazione pp. 45-70", "Esercizi SQL (12 esercizi)")."""
    text: str = Field(min_length=1, max_length=20000)

class TopicUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    completed: bool | None = None
    notes: str | None = Field(default=None, max_length=20000)
    difficulty: int | None = Field(default=None, ge=1, le=3)
    mastery: int | None = Field(default=None, ge=0, le=3)
    position: int | None = Field(default=None, ge=0, le=100000)
    kind: Kind | None = None
    size: float | None = Field(default=None, gt=0, le=5000)
    size_unit: SizeUnit | None = None
    page_from: int | None = Field(default=None, ge=0, le=100000)
    importance: Importance | None = None
    mode: Mode | None = None
    clear_size: bool = False  # torna a "solo titolo"
    # Non salvato: se il topic diventa completato, crea i task di ripasso.
    schedule_reviews: bool = False
    @field_validator('title', mode='before')
    @classmethod
    def trim(cls, value): return _trim(value)

class TopicResponse(BaseModel):
    id: int; subject_id: int; title: str; completed: bool; notes: str | None = None; difficulty: int = 2; mastery: int = 0; created_at: datetime
    position: int = 0; kind: str = 'theory'; size: float | None = None; size_unit: str | None = None; page_from: int | None = None
    importance: str = 'normal'; mode: str = 'full'; progress: float = 0; first_pass_done_at: date | None = None
    last_recall_at: date | None = None; good_streak: int = 0; weak_until: date | None = None
    model_config = ConfigDict(from_attributes=True)

class SubjectResponse(BaseModel):
    id: int; user_id: int; name: str; color: SubjectColor | None = None; created_at: datetime; topics: list[TopicResponse] = []
    model_config = ConfigDict(from_attributes=True)
