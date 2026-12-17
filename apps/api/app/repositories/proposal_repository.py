from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChangeLog, ChangeProposal, Goal, Task


async def get(db: AsyncSession, user_id: str, proposal_id: int) -> ChangeProposal | None:
    stmt = select(ChangeProposal).where(ChangeProposal.id == proposal_id, ChangeProposal.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_logs(db: AsyncSession, proposal_id: int) -> Sequence[ChangeLog]:
    """호출 전에 조정안 소유권을 확인한다."""
    stmt = select(ChangeLog).where(ChangeLog.proposal_id == proposal_id).order_by(ChangeLog.id)
    return (await db.execute(stmt)).scalars().all()


async def list_proposals(db: AsyncSession, user_id: str, status: str | None, limit: int) -> Sequence[ChangeProposal]:
    """사용자의 조정안 최신순."""
    stmt = select(ChangeProposal).where(ChangeProposal.user_id == user_id)
    if status is not None:
        stmt = stmt.where(ChangeProposal.status == status)
    return (await db.execute(stmt.order_by(ChangeProposal.id.desc()).limit(limit))).scalars().all()


async def list_logs_for(db: AsyncSession, proposal_ids: list[int]) -> Sequence[ChangeLog]:
    """호출 전에 조정안 소유권을 확인한다."""
    if not proposal_ids:
        return []
    stmt = select(ChangeLog).where(ChangeLog.proposal_id.in_(proposal_ids)).order_by(ChangeLog.id)
    return (await db.execute(stmt)).scalars().all()


async def task_info(db: AsyncSession, user_id: str, task_ids: set[int]) -> dict[int, tuple[str, bool]]:
    """작업 id → (제목, 보관 여부)."""
    if not task_ids:
        return {}
    stmt = (select(Task.id, Task.title, Task.archived_at).join(Goal, Task.goal_id == Goal.id)
            .where(Goal.user_id == user_id, Task.id.in_(task_ids)))
    return {tid: (title, archived_at is not None) for tid, title, archived_at in (await db.execute(stmt)).all()}


async def add(db: AsyncSession, obj) -> None:
    db.add(obj)
    await db.flush()


async def add_all(db: AsyncSession, objs) -> None:
    db.add_all(objs)
    await db.flush()
