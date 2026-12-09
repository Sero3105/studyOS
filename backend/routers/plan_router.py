from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from dependencies.auth_dependency import get_current_user
from dependencies.database_dependency import get_db
from models.user_models import User
from schemas.exam_schemas import ExamResponse
from schemas.plan_schemas import Decision, ExamPlanUpdate, ProgressLog, StudyPrefs
from schemas.subject_schemas import TopicResponse
from services import plan_service

router = APIRouter(prefix='/plan', tags=['Plan'])

@router.get('/prefs', response_model=StudyPrefs)
def get_prefs(user: User = Depends(get_current_user)):
    return plan_service.get_prefs(user)

@router.put('/prefs', response_model=StudyPrefs)
def put_prefs(data: StudyPrefs, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return plan_service.save_prefs(user, data, db)

@router.get('/today')
def today(minutes: int | None = Query(default=None, ge=0, le=900), energy: Literal['low', 'normal', 'high'] | None = None,
          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Suggerimento di oggi con alternative, target della settimana, proiezione per esame, avvisi ed eventuale scelta da fare."""
    return plan_service.today_plan(user, db, minutes, energy)

@router.get('/forecast')
def forecast(days: int = Query(default=60, ge=1, le=120), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Cosa c'è da fare ogni giorno (capitoli e pagine, o fase finale), per il calendario. Previsione: si ricalcola sempre."""
    return plan_service.forecast(user, db, days)

@router.put('/exams/{exam_id}', response_model=ExamResponse)
def start_exam(exam_id: int, data: ExamPlanUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try: return plan_service.start_exam(exam_id, data, user, db)
    except LookupError: raise HTTPException(status_code=404, detail='Exam not found')
    except ValueError as error: raise HTTPException(status_code=422, detail=str(error))

@router.delete('/exams/{exam_id}', status_code=status.HTTP_204_NO_CONTENT)
def stop_exam(exam_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try: plan_service.stop_exam(exam_id, user, db)
    except LookupError: raise HTTPException(status_code=404, detail='Exam not found')

@router.post('/progress')
def progress(data: ProgressLog, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try: result = plan_service.log_progress(user, data, db)
    except LookupError: raise HTTPException(status_code=404, detail='Topic not found')
    return {**result, 'topics': [TopicResponse.model_validate(t) for t in result['topics']]}

@router.post('/decide')
def decide(data: Decision, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try: return plan_service.decide(user, data, db)
    except LookupError: raise HTTPException(status_code=404, detail='No such decision')
