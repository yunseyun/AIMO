from collections.abc import Sequence
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, NotFoundError
from app.models import Task
from app.repositories import goal_repository, task_repository, user_repository
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.goal_service import GOAL_NOT_FOUND
from app.utils.time import this_monday_kst

TASK_NOT_FOUND = "작업을 찾을 수 없습니다."


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)


async def list_tasks(
    db: AsyncSession,
    user_id: str,
    *,
    week_start: date | None = None,
    unassigned: bool = False,
    task_status: str | None = None,
) -> Sequence[Task]:
    """지정한 주(생략 시 이번 주)에 배정된 작업, 또는 unassigned=True면 주 미배정 작업."""
    if unassigned and week_start is not None:
        raise _invalid("unassigned=true와 week_start는 함께 보낼 수 없습니다.")
    if week_start is not None and week_start.weekday() != 0:
        raise _invalid("week_start는 월요일 날짜여야 합니다.")
    if not unassigned and week_start is None:
        week_start = this_monday_kst()
    async with db.begin():
        return await task_repository.list_tasks(
            db, user_id, week_start=week_start, unassigned=unassigned, status=task_status
        )


async def get_task(db: AsyncSession, user_id: str, task_id: int) -> Task:
    async with db.begin():
        task = await task_repository.get_task(db, user_id, task_id)
    if task is None:
        raise NotFoundError(TASK_NOT_FOUND)
    return task


async def add_task(db: AsyncSession, user_id: str, goal_id: int, data: TaskCreate) -> Task:
    async with db.begin():
        goal = await goal_repository.get_goal(db, user_id, goal_id)
        if goal is None:
            raise NotFoundError(GOAL_NOT_FOUND)
        if goal.archived_at is not None:
            raise ConflictError("보관한 목표예요. 먼저 복원해 주세요.")
        if data.milestone_id is not None:
            milestone = await task_repository.get_milestone_in_goal(db, goal.id, data.milestone_id)
            if milestone is None:
                raise _invalid("milestone_id가 이 목표의 마일스톤이 아닙니다.")
            if milestone.archived_at is not None:
                raise ConflictError("보관한 마일스톤이에요. 먼저 복원해 주세요.")
        task = await task_repository.add(
            db,
            Task(
                goal_id=goal.id,
                milestone_id=data.milestone_id,
                title=data.title,
                est_minutes=data.est_minutes,
                done_criteria=data.done_criteria,
                week_start=data.week_start,
            ),
        )
        if task.week_start is not None:
            # 주에 배정된 작업이 늘면 그 주의 부하가 바뀐다 (S-03 9번)
            await user_repository.bump_plan_version(db, user_id)
    return task


async def update_task(db: AsyncSession, user_id: str, task_id: int, data: TaskUpdate) -> Task:
    """제목·완료 기준만 수정한다. 부하에 영향이 없어 계획 버전은 그대로다."""
    async with db.begin():
        task = await task_repository.get_task(db, user_id, task_id)
        if task is None:
            raise NotFoundError(TASK_NOT_FOUND)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(task, field, value)
        await db.flush()
    return task
