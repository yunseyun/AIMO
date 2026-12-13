from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.task import TaskOut, TaskStatus, TaskUpdate
from app.services import archive_service, task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    user_id: CurrentUserId,
    db: Db,
    week_start: Annotated[date | None, Query(description="조회할 주의 월요일. 생략 시 이번 주")] = None,
    status: Annotated[TaskStatus | None, Query()] = None,
    unassigned: Annotated[bool, Query(description="true면 주 미배정 작업만")] = False,
):
    return await task_service.list_tasks(
        db, user_id, week_start=week_start, unassigned=unassigned, task_status=status
    )


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, user_id: CurrentUserId, db: Db):
    return await task_service.get_task(db, user_id, task_id)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(task_id: int, data: TaskUpdate, user_id: CurrentUserId, db: Db):
    return await task_service.update_task(db, user_id, task_id, data)


@router.post("/{task_id}/archive", response_model=TaskOut)
async def archive_task(task_id: int, user_id: CurrentUserId, db: Db):
    return await archive_service.archive_task(db, user_id, task_id)


@router.post("/{task_id}/restore", response_model=TaskOut)
async def restore_task(task_id: int, user_id: CurrentUserId, db: Db):
    return await archive_service.restore_task(db, user_id, task_id)
