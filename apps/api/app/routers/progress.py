from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.progress import CorrectionIn, ProgressEventOut, ProgressIn, ProgressResult
from app.services import progress_service

router = APIRouter(prefix="/tasks/{task_id}/progress", tags=["progress"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=ProgressResult, status_code=status.HTTP_201_CREATED)
async def record_progress(task_id: int, data: ProgressIn, user_id: CurrentUserId, db: Db):
    return await progress_service.record(db, user_id, task_id, data)


@router.get("", response_model=list[ProgressEventOut])
async def list_progress(task_id: int, user_id: CurrentUserId, db: Db):
    return await progress_service.list_events(db, user_id, task_id)


@router.post("/{event_id}/corrections", response_model=ProgressResult, status_code=status.HTTP_201_CREATED)
async def correct_progress(task_id: int, event_id: int, data: CorrectionIn, user_id: CurrentUserId, db: Db):
    return await progress_service.correct(db, user_id, task_id, event_id, data)


@router.post("/{event_id}/undo", response_model=ProgressResult, status_code=status.HTTP_201_CREATED)
async def undo_progress(task_id: int, event_id: int, user_id: CurrentUserId, db: Db):
    return await progress_service.undo(db, user_id, task_id, event_id)
