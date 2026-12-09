"""Tabella di marcia: dal database al motore puro (services/study_plan.py) e ritorno. Nessun task futuro viene scritto."""
from dataclasses import fields, replace
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import flag_modified
from models.exam_models import Exam
from models.session_models import StudySession
from models.subject_models import Subject, Topic
from models.user_models import User
from schemas.plan_schemas import Decision, ExamPlanUpdate, ProgressLog, StudyPrefs
from services import study_plan as sp
from services.subject_service import _owned_topic

HISTORY_DAYS = 120  # sessioni lette per ritmo e capacità reale


def get_prefs(user: User) -> StudyPrefs:
    if user.plan_prefs: return StudyPrefs.model_validate(user.plan_prefs)
    # Primo uso: i giorni senza studio scelti col vecchio piano diventano giorni liberi.
    rest = [d for d in (user.preferences or {}).get('restDays') or [] if isinstance(d, int)]
    return StudyPrefs(week=['off' if i + 1 in rest else 'normal' for i in range(7)]) if rest else StudyPrefs()


def _reset(user: User, *keys: str) -> None:
    """Le preferenze o il materiale cambiano: settimana e giornata si ricalcolano (ritmo reale e isteresi restano)."""
    state = dict(user.plan_state or {})
    for k in keys or ('week', 'day'): state.pop(k, None)
    user.plan_state = state; flag_modified(user, 'plan_state')


def save_prefs(user: User, prefs: StudyPrefs, db: Session) -> StudyPrefs:
    user.plan_prefs = prefs.model_dump(mode='json')
    _reset(user)
    db.commit()
    return prefs


def _unit(t: Topic) -> sp.Unit:
    return sp.Unit(**{f.name: getattr(t, f.name) for f in fields(sp.Unit)})


def _exam_in(exam: Exam, subject: Subject) -> sp.ExamIn:
    return sp.ExamIn(exam.id, exam.title, subject.id, exam.exam_date, tuple(_unit(t) for t in subject.topics),
                     exam.exam_type, exam.priority, exam.plan_start, exam.final_days, exam.plan_buffer,
                     frozenset(date.fromisoformat(d) for d in exam.plan_days_off or []),
                     tuple(sorted(date.fromisoformat(d) for d in exam.alt_dates or [])))


def _active(user_id: int, db: Session, today: date) -> list[sp.ExamIn]:
    """Esami nella tabella di marcia: avviati, con data futura e ancora da sostenere."""
    rows = db.scalars(select(Exam).where(Exam.user_id == user_id, Exam.plan_start.is_not(None), Exam.exam_date > today,
                                         Exam.status.in_(('planned', 'in_progress')), Exam.subject_id.is_not(None)))
    subjects = {s.id: s for s in db.scalars(select(Subject).where(Subject.user_id == user_id).options(selectinload(Subject.topics)))}
    return [_exam_in(e, subjects[e.subject_id]) for e in rows if e.subject_id in subjects]


def _logs(user_id: int, db: Session, today: date) -> list[sp.Log]:
    rows = db.scalars(select(StudySession).where(StudySession.user_id == user_id, StudySession.studied_on >= today - timedelta(HISTORY_DAYS)))
    return [sp.Log(s.studied_on, s.duration_minutes, s.subject_id, s.topic_id, s.kind, s.focus) for s in rows]


def today_plan(user: User, db: Session, minutes: int | None = None, energy: str | None = None, today: date | None = None) -> dict:
    today = today or date.today()
    result, state = sp.plan(_active(user.id, db, today), get_prefs(user), _logs(user.id, db, today), user.plan_state, today, minutes, energy)
    user.plan_state = state; flag_modified(user, 'plan_state')
    db.commit()
    return result


def _owned_exam(exam_id: int, user_id: int, db: Session) -> Exam:
    exam = db.scalar(select(Exam).where(Exam.id == exam_id, Exam.user_id == user_id))
    if exam is None: raise LookupError('Exam not found')
    return exam


def forecast(user: User, db: Session, days: int = 60, today: date | None = None) -> list[dict]:
    """Previsione per il calendario: stesse quote del piano di oggi, giorno per giorno, senza toccare lo stato."""
    today = today or date.today()
    exams, prefs = _active(user.id, db, today), get_prefs(user)
    rho = (user.plan_state or {}).get('rho', {}).get('values') or [sp.RHO0] * 7
    logs = _logs(user.id, db, today)
    pace = sp.pace_factors([u for e in exams for u in e.units], logs, prefs, sp.RECALL[prefs.recall_share])
    f = {s: v[0] for s, v in pace.items()}
    used = sum(s.minutes for s in logs if s.day == today)
    return sp.forecast(sp.evaluate(exams, prefs, rho, f, today, used), f, today, days)


def start_exam(exam_id: int, data: ExamPlanUpdate, user: User, db: Session, today: date | None = None) -> Exam:
    """L'esame entra nella tabella di marcia (o ne cambiano i dati). Il margine si rifissa qui: è la baseline [P: CCPM]."""
    today = today or date.today()
    exam = _owned_exam(exam_id, user.id, db)
    if exam.exam_date is None: raise ValueError('no_date')
    if exam.exam_date <= today + timedelta(1): raise ValueError('too_close')
    subject = db.scalar(select(Subject).where(Subject.id == exam.subject_id).options(selectinload(Subject.topics)))
    if subject is None or not subject.topics: raise ValueError('no_subject')
    values = data.model_dump(exclude_unset=True, exclude={'clear_final_days', 'plan_start'})
    for k, v in values.items():
        if v is not None: setattr(exam, k, [d.isoformat() for d in v] if k == 'alt_dates' else v)
    if data.clear_final_days: exam.final_days = None
    exam.plan_start = max(data.plan_start or exam.plan_start or today, today) if data.plan_start or exam.plan_start is None else exam.plan_start
    exam.plan_buffer = None
    others = [e for e in _active(user.id, db, today) if e.id != exam.id]
    prefs, rho = get_prefs(user), (user.plan_state or {}).get('rho', {}).get('values') or [sp.RHO0] * 7
    mine = _exam_in(exam, subject)
    ev = sp.evaluate(others + [mine], prefs, rho, {}, today)
    exam.plan_buffer = round(next(t.buffer for t in ev.tls if t.exam.id == exam.id), 1)
    _reset(user)
    db.commit(); db.refresh(exam)
    return exam


def stop_exam(exam_id: int, user: User, db: Session) -> None:
    exam = _owned_exam(exam_id, user.id, db)
    exam.plan_start = None; exam.plan_buffer = None
    _reset(user)
    db.commit()


def _apply_topic(topic: Topic, values: dict) -> None:
    for k, v in values.items(): setattr(topic, k, v)
    topic.mastery = sp.mastery_of(topic)
    topic.completed = topic.mastery >= 2


def log_progress(user: User, data: ProgressLog, db: Session, today: date | None = None) -> dict:
    """Chiusura di una sessione: avanzamento sull'argomento nuovo e autovalutazione dei capitoli richiamati."""
    today = today or date.today()
    hint, changed = None, []
    if data.topic_id is not None:
        topic = _owned_topic(data.topic_id, user.id, db)
        values = {}
        if data.amount and topic.size: values['progress'] = min(1.0, topic.progress + data.amount / topic.size)
        if (data.done or values.get('progress', 0) >= 0.999) and topic.first_pass_done_at is None:
            values |= sp.first_pass_fields(topic, today)
            minutes = sum(s.duration_minutes for s in db.scalars(select(StudySession).where(
                StudySession.user_id == user.id, StudySession.topic_id == topic.id, StudySession.kind.in_(('study', 'exercises', 'lab')))))
            subject = db.get(Subject, topic.subject_id)
            pace = sp.pace_factors([_unit(t) for t in subject.topics if t.id != topic.id], _logs(user.id, db, today), get_prefs(user), 0.2)
            suggested = sp.difficulty_hint(_unit(topic), minutes, {topic.subject_id: pace.get(topic.subject_id, (1.0, 0))[0]})
            if suggested: hint = {'topic_id': topic.id, 'title': topic.title, 'difficulty': suggested}
        _apply_topic(topic, values); changed.append(topic)
    for r in data.recall:
        topic = _owned_topic(r.topic_id, user.id, db)
        _apply_topic(topic, sp.recall_fields(topic, r.rating, today)); changed.append(topic)
    _reset(user, 'day')
    db.commit()
    for t in changed: db.refresh(t)
    return {'topics': changed, 'difficulty_hint': hint}


def mark_mistake(topic: Topic, today: date) -> None:
    """Errore annotato nel quaderno: il capitolo diventa più difficile e torna nel richiamo (il chiamante fa il commit)."""
    _apply_topic(topic, sp.mistake_fields(topic, today))


def decide(user: User, data: Decision, db: Session, today: date | None = None) -> dict:
    """Lo studente sceglie un'opzione del menu (o lo chiude). Il motore propone, non sceglie mai da solo."""
    today = today or date.today()
    decision = today_plan(user, db, today=today)['decision']
    if not decision or decision['exam_id'] != data.exam_id: raise LookupError('No decision')
    state = dict(user.plan_state or {})
    if data.option == 'dismiss':
        state.setdefault('dismissed', {})[str(data.exam_id)] = {'week': sp._monday(today).isoformat(), 'deficit': decision.get('deficit_minutes', 0)}
        user.plan_state = state; flag_modified(user, 'plan_state'); db.commit()
        return today_plan(user, db, today=today)
    option = next((o for o in decision['options'] if o['key'] == data.option), None)
    if option is None: raise LookupError('No option')
    apply = option['apply']
    if 'prefs' in apply: user.plan_prefs = get_prefs(user).model_copy(update=apply['prefs']).model_dump(mode='json')
    if 'exam' in apply:
        exam = _owned_exam(data.exam_id, user.id, db)
        if 'final_days' in apply['exam']: exam.final_days = None
        if 'exam_date' in apply['exam']:
            exam.exam_date = date.fromisoformat(apply['exam']['exam_date'])
            exam.alt_dates = [d for d in exam.alt_dates or [] if d > apply['exam']['exam_date']]
    for tid, values in apply.get('units', {}).items(): _apply_topic(_owned_topic(int(tid), user.id, db), values)
    if 'stuck_reset' in apply: state.get('stuck', {}).pop(apply['stuck_reset'], None)
    user.plan_state = state
    _reset(user)
    db.commit()
    return today_plan(user, db, today=today)
