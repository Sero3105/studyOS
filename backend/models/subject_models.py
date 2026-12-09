"""Subjects and their topics, owned by a user."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from database import Base

def utcnow(): return datetime.now(timezone.utc)

class Subject(Base):
    __tablename__ = 'subjects'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    color = Column(String(16), nullable=True)  # NULL = colore scelto dal frontend in base all'id
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    user = relationship('User', back_populates='subjects')
    topics = relationship('Topic', back_populates='subject', cascade='all, delete-orphan', order_by='(Topic.position, Topic.id)')

class Topic(Base):
    __tablename__ = 'topics'
    id = Column(Integer, primary_key=True)
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    completed = Column(Boolean, nullable=False, default=False)
    notes = Column(Text, nullable=True)
    difficulty = Column(Integer, nullable=False, default=2, server_default='2')  # 1 facile, 2 media, 3 difficile
    # 0 da fare, 1 studiato, 2 ripassato, 3 sicuro. `completed` resta = mastery >= 1 (piani, obiettivi, condivisione).
    mastery = Column(Integer, nullable=False, default=0, server_default='0')
    # Tabella di marcia (services/study_plan.py): l'argomento è un'unità di studio, in ordine di corso e misurata.
    position = Column(Integer, nullable=False, default=0, server_default='0')  # ordine del corso
    kind = Column(String(12), nullable=False, default='theory', server_default='theory')  # theory, exercises, past_exam, lab, other
    size = Column(Float, nullable=True)  # quanto materiale, in size_unit; NULL = solo titolo
    size_unit = Column(String(12), nullable=True)  # pages, slides, exercises, papers, minutes
    page_from = Column(Integer, nullable=True)  # prima pagina, per mostrare "pp. 80–95"
    importance = Column(String(8), nullable=False, default='normal', server_default='normal')  # core, normal, extra
    mode = Column(String(8), nullable=False, default='full', server_default='full')  # full, light (lettura veloce), skip
    progress = Column(Float, nullable=False, default=0, server_default='0')  # quota della prima passata fatta, 0-1
    first_pass_done_at = Column(Date, nullable=True)
    # Memoria del capitolo (FSRS): serve solo a scegliere cosa richiamare, mai a fissare date.
    mem_s = Column(Float, nullable=True)  # stabilità in giorni
    mem_d = Column(Float, nullable=True)  # difficoltà 1-10
    last_recall_at = Column(Date, nullable=True)
    good_streak = Column(Integer, nullable=False, default=0, server_default='0')  # "ricordavo bene" di fila, in giorni diversi
    weak_until = Column(Date, nullable=True)  # errori o richiamo fallito: priorità nel richiamo fino a questa data
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    subject = relationship('Subject', back_populates='topics')
    cards = relationship('Card', back_populates='topic', cascade='all, delete-orphan')
    mistakes = relationship('Mistake', back_populates='topic', cascade='all, delete-orphan')
