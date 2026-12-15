from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, Milestone, Task


def _owned():
    """작업 → 목표 소유자로 범위를 제한한 기본 쿼리."""
    return select(Task).join(Goal, Task.goal_id == Goal.id)


async def get_task(db: AsyncSession, user_id: str, task_id: int) -> Task | None:
    stmt = _owned().where(Task.id == task_id, Goal.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_tasks(
    db: AsyncSession,
    user_id: str,
    *,
    week_start: date | None,
    unassigned: bool,
    status: str | None,
) -> Sequence[Task]:
    stmt = _owned().where(Goal.user_id == user_id, Task.archived_at.is_(None))
    stmt = stmt.where(Task.week_start.is_(None)) if unassigned else stmt.where(Task.week_start == week_start)
    if status is not None:
        stmt = stmt.where(Task.status == status)
    return (await db.execute(stmt.order_by(Task.id))).scalars().all()


async def get_milestone_in_goal(db: AsyncSession, goal_id: int, milestone_id: int) -> Milestone | None:
    """호출 전에 목표 소유권을 확인한다."""
    stmt = select(Milestone).where(Milestone.id == milestone_id, Milestone.goal_id == goal_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def add(db: AsyncSession, task: Task) -> Task:
    db.add(task)
    await db.flush()
    return task


async def list_week_load_tasks(db: AsyncSession, user_id: str, week_start: date) -> Sequence[Task]:
    """부하 계산 대상: 그 주에 배정된 todo·partial 작업 (보관한 작업 제외)."""
    stmt = _owned().where(
        Goal.user_id == user_id, Task.week_start == week_start, Task.status.in_(("todo", "partial")),
        Task.archived_at.is_(None),
    )
    return (await db.execute(stmt.order_by(Task.id))).scalars().all()


async def list_active_chat_tasks(db: AsyncSession, user_id: str) -> Sequence[Task]:
    """채팅 대상 후보는 본인 소유의 활성 목표에 속한 미보관 작업만 조회한다."""
    stmt = _owned().where(
        Goal.user_id == user_id, Goal.archived_at.is_(None), Goal.status == "active",
        Task.archived_at.is_(None),
    ).order_by(Task.id)
    return (await db.execute(stmt)).scalars().all()
