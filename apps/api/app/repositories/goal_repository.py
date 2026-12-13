from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, Milestone, Task


async def list_goals(db: AsyncSession, user_id: str, *, archived: bool = False) -> Sequence[Goal]:
    """archived=False면 보관하지 않은 목표만, True면 보관한 목표만."""
    stmt = select(Goal).where(Goal.user_id == user_id)
    stmt = stmt.where(Goal.archived_at.is_not(None) if archived else Goal.archived_at.is_(None))
    return (await db.execute(stmt.order_by(Goal.id))).scalars().all()


async def get_goal(db: AsyncSession, user_id: str, goal_id: int) -> Goal | None:
    """소유자가 일치하는 목표만 반환한다."""
    stmt = select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_milestones(db: AsyncSession, goal_id: int, *, include_archived: bool = False) -> Sequence[Milestone]:
    """호출 전에 get_goal로 소유권을 확인한다."""
    stmt = select(Milestone).where(Milestone.goal_id == goal_id)
    if not include_archived:
        stmt = stmt.where(Milestone.archived_at.is_(None))
    return (await db.execute(stmt.order_by(Milestone.month_index, Milestone.id))).scalars().all()


async def list_tasks(
    db: AsyncSession, goal_id: int, *, include_archived: bool = False, milestone_id: int | None = None
) -> Sequence[Task]:
    """호출 전에 get_goal로 소유권을 확인한다. milestone_id를 주면 그 마일스톤의 작업만."""
    stmt = select(Task).where(Task.goal_id == goal_id)
    if milestone_id is not None:
        stmt = stmt.where(Task.milestone_id == milestone_id)
    if not include_archived:
        stmt = stmt.where(Task.archived_at.is_(None))
    return (await db.execute(stmt.order_by(Task.id))).scalars().all()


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
