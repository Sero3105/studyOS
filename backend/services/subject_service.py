from datetime import date, timedelta
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, selectinload
from models.exam_models import Exam
from models.goal_models import Goal
from models.subject_models import Subject, Topic
from models.session_models import StudySession, StudySitting
from models.task_models import Task
from models.user_models import User
import re
from schemas.subject_schemas import SubjectCreate, SubjectUpdate, TopicCreate, TopicImport, TopicUpdate
from services import study_plan

def _material_changed(user_id: int, db: Session) -> None:
    """Argomenti aggiunti, cambiati o tolti: la giornata e la settimana della tabella di marcia si ricalcolano
    (come plan_service._reset), altrimenti oggi resta il suggerimento calcolato col materiale di prima."""
    user = db.get(User, user_id)
    if user and user.plan_state: user.plan_state = {k: v for k, v in user.plan_state.items() if k not in ('week', 'day')}

def list_subjects(user_id: int, db: Session) -> list[Subject]:
    return list(db.scalars(select(Subject).where(Subject.user_id == user_id).options(selectinload(Subject.topics)).order_by(Subject.name)))

def _adopt_exams(subject: Subject, db: Session) -> None:
    """Esami ancora senza materia con lo stesso nome (senza maiuscole) vengono collegati per id."""
    db.execute(update(Exam).where(Exam.user_id == subject.user_id, Exam.subject_id.is_(None),
                                  func.lower(func.trim(Exam.subject)) == subject.name.strip().lower()).values(subject_id=subject.id))

def create_subject(data: SubjectCreate, user_id: int, db: Session) -> Subject:
    subject = Subject(user_id=user_id, name=data.name, color=data.color)
    db.add(subject); db.flush()
    _adopt_exams(subject, db)
    db.commit(); db.refresh(subject)
    return subject

def update_subject(subject_id: int, data: SubjectUpdate, user_id: int, db: Session) -> Subject:
    subject = get_owned_subject(subject_id, user_id, db)
    values = data.model_dump(exclude_unset=True)
    for field, value in values.items(): setattr(subject, field, value)
    if 'name' in values:
        # Gli esami collegati seguono il nuovo nome.
        db.execute(update(Exam).where(Exam.user_id == user_id, Exam.subject_id == subject.id).values(subject=subject.name))
        _adopt_exams(subject, db)
    db.commit(); db.refresh(subject)
    return subject

def get_owned_subject(subject_id: int, user_id: int, db: Session) -> Subject:
    subject = db.scalar(select(Subject).where(Subject.id == subject_id, Subject.user_id == user_id).options(selectinload(Subject.topics)))
    if subject is None: raise LookupError('Subject not found')
    return subject

def _unlink(user_id: int, db: Session, column: str, ids: list[int]) -> None:
    """SQLite qui non applica le foreign key: task, sessioni e sedute vanno scollegati a mano, o restano con id orfani."""
    for model in (Task, StudySession, StudySitting):
        db.execute(update(model).where(model.user_id == user_id, getattr(model, column).in_(ids)).values({column: None}))

def delete_subject(subject_id: int, user_id: int, db: Session) -> None:
    subject = get_owned_subject(subject_id, user_id, db)
    _unlink(user_id, db, 'subject_id', [subject.id])
    _unlink(user_id, db, 'topic_id', [t.id for t in subject.topics])
    # Materia ed esame sono una scheda sola: eliminando la materia se ne vanno anche i suoi esami.
    for exam in db.scalars(select(Exam).where(Exam.user_id == user_id, Exam.subject_id == subject.id)): db.delete(exam)
    db.execute(update(Goal).where(Goal.user_id == user_id, Goal.subject_id == subject.id).values(subject_id=None))
    _material_changed(user_id, db)
    db.delete(subject); db.commit()

def create_topic(subject_id: int, data: TopicCreate, user_id: int, db: Session) -> Topic:
    subject = get_owned_subject(subject_id, user_id, db)
    topic = Topic(subject_id=subject.id, position=_next_position(subject), **data.model_dump())
    _material_changed(user_id, db)
    db.add(topic); db.commit(); db.refresh(topic)
    return topic

def _next_position(subject: Subject) -> int:
    return max((t.position for t in subject.topics), default=-1) + 1

_UNITS = {'pagine': 'pages', 'pagina': 'pages', 'pag': 'pages', 'pp': 'pages', 'p': 'pages', 'slide': 'slides', 'slides': 'slides',
          'esercizi': 'exercises', 'esercizio': 'exercises', 'es': 'exercises', 'temi': 'papers', 'tema': 'papers', 'esami': 'papers',
          'min': 'minutes', 'minuti': 'minutes', 'pages': 'pages', 'exercises': 'exercises'}
_RANGE = re.compile(r'\(?\b(?:pp?\.?|pag(?:ine|\.)?|pages?)\s*(\d+)\s*[-–—]\s*(\d+)\)?\s*$', re.I)
_COUNT = re.compile(r'\(?\b(\d+(?:[.,]\d+)?)\s*(pagine|pagina|pag|pp|slides?|esercizi[oi]?|es|temi|tema|esami|minuti|min|pages|exercises)\.?\)?\s*$', re.I)
_BARE = re.compile(r'\(?\b(\d+)\s*[-–—]\s*(\d+)\)?\s*$')

def parse_index(text: str) -> list[TopicCreate]:
    """Una riga per argomento: "Cap. 3 Normalizzazione pp. 45-70" → 26 pagine da p. 45; "Esercizi SQL (12 esercizi)" → 12 esercizi;
    "Temi d'esame 2023 (4 temi)" → 4 temi d'esame. Righe vuote ignorate, il resto resta "solo titolo"."""
    out = []
    for raw in text.splitlines():
        line = raw.strip(' \t-•*·')
        if not line: continue
        size = unit = start = None
        if m := _RANGE.search(line) or _BARE.search(line):
            a, b = int(m[1]), int(m[2])
            if b >= a: size, unit, start, line = b - a + 1, 'pages', a, line[:m.start()]
        elif m := _COUNT.search(line):
            size, unit, line = float(m[1].replace(',', '.')), _UNITS[m[2].lower().rstrip('.')], line[:m.start()]
        title = line.strip(' \t-–—:,;(')
        if not title: continue
        low = title.lower()
        kind = 'past_exam' if unit == 'papers' or re.search(r'\b(tem[ai]|esam[ei]|appell[oi]|simulazion)', low) and 'esercit' not in low \
            else 'exercises' if unit == 'exercises' or low.startswith(('eserciz', 'esercitaz', 'exercise')) else 'theory'
        if kind == 'past_exam' and unit is None: size, unit = 1, 'papers'
        out.append(TopicCreate(title=title[:200], kind=kind, size=size, size_unit=unit, page_from=start))
    return out[:300]

def import_topics(subject_id: int, data: TopicImport, user_id: int, db: Session) -> list[Topic]:
    """Aggiunge in coda gli argomenti dell'indice incollato, nell'ordine delle righe."""
    subject = get_owned_subject(subject_id, user_id, db)
    start = _next_position(subject)
    topics = [Topic(subject_id=subject.id, position=start + i, **t.model_dump()) for i, t in enumerate(parse_index(data.text))]
    if not topics: raise ValueError('empty')
    _material_changed(user_id, db)
    db.add_all(topics); db.commit()
    for t in topics: db.refresh(t)
    return topics

def _owned_topic(topic_id: int, user_id: int, db: Session) -> Topic:
    topic = db.scalar(select(Topic).join(Subject).where(Topic.id == topic_id, Subject.user_id == user_id))
    if topic is None: raise LookupError('Topic not found')
    return topic


def update_topic(topic_id: int, data: TopicUpdate, user_id: int, db: Session) -> Topic:
    topic = _owned_topic(topic_id, user_id, db)
    values = {k: v for k, v in data.model_dump(exclude_unset=True, exclude={'schedule_reviews', 'clear_size'}).items() if v is not None}
    if data.clear_size: values |= {'size': None, 'size_unit': None, 'page_from': None}
    # Stato scelto a mano: la memoria del capitolo (tabella di marcia) si allinea.
    if 'mastery' in values and values['mastery'] != topic.mastery: values |= study_plan.mastery_fields(topic, values['mastery'], date.today())
    # Metodo di studio: da fare → da ripassare (studiato una volta) → ripassato → sicuro.
    # "Completato" vuol dire almeno ripassato: studiarlo una volta sola non basta.
    if 'mastery' in values: values['completed'] = values['mastery'] >= 2
    elif 'completed' in values:
        values['mastery'] = max(topic.mastery, 2) if values['completed'] else 0
        if values['mastery'] != topic.mastery: values |= study_plan.mastery_fields(topic, values['mastery'], date.today())
    newly_studied = values.get('mastery', 0) >= 1 and topic.mastery == 0
    reopened = values.get('mastery') == 0 and topic.mastery > 0
    open_reviews = (Task.user_id == user_id, Task.topic_id == topic.id, Task.title.startswith('↻'), Task.status != 'done')
    for field, value in values.items(): setattr(topic, field, value)
    if reopened: db.execute(delete(Task).where(*open_reviews))
    in_roadmap = db.scalar(select(Exam.id).where(Exam.subject_id == topic.subject_id, Exam.plan_start.is_not(None)).limit(1)) is not None
    if newly_studied and data.schedule_reviews and not in_roadmap and db.scalar(select(Task.id).where(*open_reviews).limit(1)) is None:
        # Solo il primo ripasso: i successivi li crea il completamento, in base a com'è andato (vedi task_service).
        db.add(Task(user_id=user_id, title=f'↻ {topic.title}'[:200], due_date=date.today() + timedelta(days=1),
                    priority='medium', subject_id=topic.subject_id, topic_id=topic.id, review_interval=1))
    _material_changed(user_id, db)
    db.commit(); db.refresh(topic)
    return topic

def delete_topic(topic_id: int, user_id: int, db: Session) -> None:
    topic = _owned_topic(topic_id, user_id, db)
    _unlink(user_id, db, 'topic_id', [topic.id])
    _material_changed(user_id, db)
    db.delete(topic); db.commit()
