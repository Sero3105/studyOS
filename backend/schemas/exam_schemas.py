from datetime import date, datetime, time
from enum import Enum
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

class ExamStatus(str, Enum):
    PLANNED='planned'; IN_PROGRESS='in_progress'; PASSED='passed'; FAILED='failed'
class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=120)
    exam_date: date | None = None  # None = data da fissare
    exam_time: time | None = None
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    status: ExamStatus = ExamStatus.PLANNED
    cfu: int | None = Field(default=None, ge=1, le=30)
    grade: int | None = Field(default=None, ge=18, le=30)
    honors: bool = False
    graded: bool = True  # False = senza voto (idoneità, tirocinio, prova finale)
    plan_days_off: list[date] = Field(default=[], max_length=120)  # giorni liberi del piano di questo esame
    @field_serializer('plan_days_off')
    def days_as_text(self, days):  # la colonna è JSON: date ISO, ordinate e senza doppioni
        return None if days is None else sorted({d.isoformat() for d in days})
    @model_validator(mode='after')
    def honors_need_30(self):
        if self.honors and self.grade != 30: raise ValueError('La lode richiede voto 30')
        if not self.graded and self.grade is not None: raise ValueError('Senza voto: niente voto')
        return self
    @field_validator('title','subject','location','notes', mode='before')
    @classmethod
    def trim(cls, value):
        if value is None: return None
        value = str(value).strip()
        return value or None
class ExamUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    subject: str | None = Field(default=None, min_length=1, max_length=120)
    exam_date: date | None = None
    exam_time: time | None = None
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    status: ExamStatus | None = None
    cfu: int | None = Field(default=None, ge=1, le=30)
    grade: int | None = Field(default=None, ge=18, le=30)
    honors: bool | None = None
    graded: bool | None = None
    plan_days_off: list[date] | None = Field(default=None, max_length=120)
    @field_serializer('plan_days_off')
    def days_as_text(self, days):  # la colonna è JSON: date ISO, ordinate e senza doppioni
        return None if days is None else sorted({d.isoformat() for d in days})
    @field_validator('title','subject','location','notes', mode='before')
    @classmethod
    def trim(cls, value):
        if value is None: return None
        value = str(value).strip()
        return value or None
    # Si possono omettere, non svuotare: le colonne sono NOT NULL.
    @field_validator('title','subject','status','honors','graded','plan_days_off')
    @classmethod
    def not_null(cls, value):
        if value is None: raise ValueError('Field cannot be empty')
        return value
class AttemptCreate(BaseModel):
    outcome: Literal['failed', 'rejected']  # bocciato, oppure voto rifiutato
    grade: int | None = Field(default=None, ge=18, le=30)
class AttemptResponse(AttemptCreate):
    id: int; exam_date: date
    model_config = ConfigDict(from_attributes=True)
class ExamResponse(BaseModel):
    id:int; user_id:int; title:str; subject:str; subject_id:int|None=None; exam_date:date|None; exam_time:time|None; location:str|None; notes:str|None; status:ExamStatus; cfu:int|None; grade:int|None; honors:bool; graded:bool=True; plan_days_off:list[date]=[]; exam_type:str='oral'; priority:int=2; alt_dates:list[date]=[]; plan_start:date|None=None; final_days:int|None=None; created_at:datetime; updated_at:datetime
    attempts: list[AttemptResponse] = []
    model_config=ConfigDict(from_attributes=True)
