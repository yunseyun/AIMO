from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChangeLog, ChangeProposal


async def get(db: AsyncSession, user_id: str, proposal_id: int) -> ChangeProposal | None:
    stmt = select(ChangeProposal).where(ChangeProposal.id == proposal_id, ChangeProposal.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_logs(db: AsyncSession, proposal_id: int) -> Sequence[ChangeLog]:
    """호출 전에 조정안 소유권을 확인한다."""
    stmt = select(ChangeLog).where(ChangeLog.proposal_id == proposal_id).order_by(ChangeLog.id)
    return (await db.execute(stmt)).scalars().all()


async def add(db: AsyncSession, obj) -> None:
    db.add(obj)
    await db.flush()


async def add_all(db: AsyncSession, objs) -> None:
    db.add_all(objs)
    await db.flush()
