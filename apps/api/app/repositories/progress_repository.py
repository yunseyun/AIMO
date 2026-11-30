from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProgressEvent


async def list_events(db: AsyncSession, task_id: int) -> Sequence[ProgressEvent]:
    """호출 전에 작업 소유권을 확인한다."""
    stmt = select(ProgressEvent).where(ProgressEvent.task_id == task_id).order_by(ProgressEvent.id)
    return (await db.execute(stmt)).scalars().all()


async def latest_event(db: AsyncSession, task_id: int) -> ProgressEvent | None:
    stmt = select(ProgressEvent).where(ProgressEvent.task_id == task_id).order_by(ProgressEvent.id.desc()).limit(1)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_event(db: AsyncSession, task_id: int, event_id: int) -> ProgressEvent | None:
    stmt = select(ProgressEvent).where(ProgressEvent.id == event_id, ProgressEvent.task_id == task_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def add(db: AsyncSession, event: ProgressEvent) -> ProgressEvent:
    db.add(event)
    await db.flush()
    return event
