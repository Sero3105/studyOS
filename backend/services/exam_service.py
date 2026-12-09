from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from models.exam_models import Exam, ExamAttempt
from models.subject_models import Subject
from schemas.exam_schemas import ExamCreate
def link_subject(exam:Exam, db:Session)->None:
    """Collega l'esame per id alla materia con lo stesso nome; se non c'è, la crea: ogni esame ha sempre la sua materia."""
    name=exam.subject.strip()
    subject_id=db.scalar(select(func.min(Subject.id)).where(Subject.user_id==exam.user_id, func.lower(func.trim(Subject.name))==name.lower()))
    if subject_id is None:
        subject=Subject(user_id=exam.user_id, name=name); db.add(subject); db.flush(); subject_id=subject.id
    exam.subject_id=subject_id
def create_exam(data: ExamCreate, user_id:int, db:Session)->Exam:
    exam=Exam(user_id=user_id, **data.model_dump())
    link_subject(exam, db)
    try: db.add(exam); db.commit(); db.refresh(exam); return exam
    except SQLAlchemyError: db.rollback(); raise
def _owned_exam(exam_id:int, user_id:int, db:Session)->Exam:
    exam=db.scalar(select(Exam).where(Exam.id==exam_id, Exam.user_id==user_id))
    if exam is None: raise LookupError('Exam not found')
    return exam
def update_exam(exam_id:int, data, user_id:int, db:Session)->Exam:
    exam=_owned_exam(exam_id,user_id,db)
    values=data.model_dump(exclude_unset=True)
    for field,value in values.items(): setattr(exam,field,value)
    if 'subject' in values: link_subject(exam, db)
    if exam.honors and exam.grade != 30: raise ValueError('La lode richiede voto 30')
    if not exam.graded and exam.grade is not None: raise ValueError('Senza voto: niente voto')
    try: db.commit(); db.refresh(exam); return exam
    except SQLAlchemyError: db.rollback(); raise
def record_attempt(exam_id:int, data, user_id:int, db:Session)->Exam:
    """Saves the current sitting as a failed/rejected attempt; the exam goes back to planned, waiting for the next date."""
    exam=_owned_exam(exam_id,user_id,db)
    if exam.exam_date is None: raise ValueError('no_date')
    exam.attempts.append(ExamAttempt(user_id=user_id, exam_date=exam.exam_date, **data.model_dump()))
    exam.status='planned'; exam.exam_date=None; exam.exam_time=None; exam.grade=None; exam.honors=False
    db.commit(); db.refresh(exam)
    return exam
def delete_exam(exam_id:int, user_id:int, db:Session)->None:
    exam=_owned_exam(exam_id,user_id,db); db.delete(exam); db.commit()
def list_user_exams(user_id:int, db:Session)->list[Exam]:
    # Esami di prima dell'unione materia-esame: ricevono la loro materia alla prima lettura.
    orphans=list(db.scalars(select(Exam).where(Exam.user_id==user_id, Exam.subject_id.is_(None))))
    for exam in orphans: link_subject(exam, db)
    if orphans: db.commit()
    return list(db.scalars(select(Exam).where(Exam.user_id==user_id).order_by(case((Exam.exam_date.is_(None),1),else_=0), Exam.exam_date, case((Exam.exam_time.is_(None),1),else_=0), Exam.exam_time, Exam.id)))
