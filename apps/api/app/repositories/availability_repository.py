from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AvailabilityChange, AvailabilityPattern, WeeklyAvailability


async def get_pattern(db: AsyncSession, user_id: str) -> AvailabilityPattern | None:
    return await db.get(AvailabilityPattern, user_id)


async def get_week(db: AsyncSession, user_id: str, week_start: date) -> WeeklyAvailability | None:
    stmt = select(WeeklyAvailability).where(
        WeeklyAvailability.user_id == user_id, WeeklyAvailability.week_start == week_start
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def latest_change(db: AsyncSession, user_id: str, week_start: date) -> AvailabilityChange | None:
    stmt = (
        select(AvailabilityChange)
        .where(AvailabilityChange.user_id == user_id, AvailabilityChange.week_start == week_start)
        .order_by(AvailabilityChange.id.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def add(db: AsyncSession, obj) -> None:
    db.add(obj)
    await db.flush()


async def delete(db: AsyncSession, obj) -> None:
    await db.delete(obj)
    await db.flush()
