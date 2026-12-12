from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Semester


async def find_overlapping(db: AsyncSession, user_id: str, start: date, end: date) -> Semester | None:
    """[start, end]와 하루라도 겹치는 같은 사용자의 학기."""
    stmt = (
        select(Semester)
        .where(Semester.user_id == user_id, Semester.start_date <= end, Semester.end_date >= start)
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def find_current(db: AsyncSession, user_id: str, today: date) -> Semester | None:
    """현재 학기: 종료일이 오늘 이후인 학기 중 시작일이 가장 빠른 학기."""
    stmt = (
        select(Semester)
        .where(Semester.user_id == user_id, Semester.end_date >= today)
        .order_by(Semester.start_date, Semester.id)
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def add(db: AsyncSession, semester: Semester) -> Semester:
    db.add(semester)
    await db.flush()
    return semester
