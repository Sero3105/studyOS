from datetime import datetime, timezone
from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, Time, false, true
from sqlalchemy.orm import relationship
from database import Base

def utcnow(): return datetime.now(timezone.utc)
class Exam(Base):
    __tablename__ = 'exams'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    subject = Column(String(120), nullable=False)
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=True)  # materia con quel nome, se esiste
    exam_date = Column(Date, nullable=True, index=True)  # NULL = appello non ancora fissato
    exam_time = Column(Time, nullable=True)
    location = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default='planned')
    cfu = Column(Integer, nullable=True)
    grade = Column(Integer, nullable=True)
    honors = Column(Boolean, nullable=False, default=False, server_default=false())
    # False = attività senza voto (idoneità, tirocinio, prova finale): conta nei CFU, non nelle medie.
    graded = Column(Boolean, nullable=False, default=True, server_default=true())
    # Giorni liberi del piano di questo esame (date ISO): valgono solo per lui, non per gli altri esami.
    plan_days_off = Column(JSON, nullable=False, default=list, server_default='[]')
    # Tabella di marcia: l'esame ci entra quando ha plan_start.
    exam_type = Column(String(16), nullable=False, default='oral', server_default='oral')  # oral, written, written_oral
    priority = Column(Integer, nullable=False, default=2, server_default='2')  # 1 bassa, 2 normale, 3 alta
    alt_dates = Column(JSON, nullable=False, default=list, server_default='[]')  # appelli successivi (date ISO)
    plan_start = Column(Date, nullable=True)
    final_days = Column(Integer, nullable=True)  # giorni di ripasso finale scelti; NULL = automatico
    plan_buffer = Column(Float, nullable=True)  # margine in minuti, fissato all'avvio del piano
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    user = relationship('User', back_populates='exams')
    attempts = relationship('ExamAttempt', back_populates='exam', cascade='all, delete-orphan', order_by='ExamAttempt.exam_date')

class ExamAttempt(Base):
    """Appello già sostenuto senza superare l'esame (bocciato o voto rifiutato); l'esame resta il contenitore."""
    __tablename__ = 'exam_attempts'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    exam_id = Column(Integer, ForeignKey('exams.id'), nullable=False, index=True)
    exam_date = Column(Date, nullable=False)
    outcome = Column(String(20), nullable=False)  # 'failed' o 'rejected'
    grade = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    exam = relationship('Exam', back_populates='attempts')
