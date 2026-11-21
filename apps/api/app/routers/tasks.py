from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import get_current_user_id
from app.schemas import AvailabilityIn, LoadOut, ProgressIn, ProgressOut, TaskOut
from app.services import planning_service, progress_service

router = APIRouter(tags=["tasks"])


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(status: str | None = None, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    tasks = planning_service.user_tasks(db, user_id)
    return [t for t in tasks if status is None or t.status == status]


@router.post("/tasks/{task_id}/progress", response_model=ProgressOut)
def record_progress(
    task_id: int, data: ProgressIn, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)
):
    task, event = progress_service.record_progress(db, user_id, task_id, data)
    return ProgressOut(task=TaskOut.model_validate(task), event_id=event.id)


@router.get("/load", response_model=LoadOut)
def get_load(db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    """이번 주 남은 작업량 vs 가용 시간 (코드 계산)."""
    return planning_service.current_load(db, user_id)


@router.put("/availability", response_model=LoadOut)
def set_availability(data: AvailabilityIn, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    planning_service.set_availability(db, user_id, data.available_minutes, data.buffer_ratio)
    return planning_service.current_load(db, user_id)
