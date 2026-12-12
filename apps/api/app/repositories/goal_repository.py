from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, Milestone, Task


async def list_goals(db: AsyncSession, user_id: str) -> Sequence[Goal]:
    stmt = select(Goal).where(Goal.user_id == user_id).order_by(Goal.id)
    return (await db.execute(stmt)).scalars().all()


async def get_goal(db: AsyncSession, user_id: str, goal_id: int) -> Goal | None:
    """소유자가 일치하는 목표만 반환한다."""
    stmt = select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_milestones(db: AsyncSession, goal_id: int) -> Sequence[Milestone]:
    """호출 전에 get_goal로 소유권을 확인한다."""
    stmt = select(Milestone).where(Milestone.goal_id == goal_id).order_by(Milestone.month_index, Milestone.id)
    return (await db.execute(stmt)).scalars().all()


async def list_tasks(db: AsyncSession, goal_id: int) -> Sequence[Task]:
    """호출 전에 get_goal로 소유권을 확인한다."""
    stmt = select(Task).where(Task.goal_id == goal_id).order_by(Task.id)
    return (await db.execute(stmt)).scalars().all()


async def add_all(db: AsyncSession, objs: Sequence[object]) -> None:
    db.add_all(objs)
    await db.flush()


async def get_milestone(db: AsyncSession, user_id: str, milestone_id: int) -> Milestone | None:
    """소유자(목표의 user_id)가 일치하는 마일스톤만 반환한다."""
    stmt = (
        select(Milestone)
        .join(Goal, Milestone.goal_id == Goal.id)
        .where(Milestone.id == milestone_id, Goal.user_id == user_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()
