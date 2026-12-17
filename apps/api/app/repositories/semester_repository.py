from collections.abc import Sequence
from datetime import date, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, Semester, Task


async def find_overlapping(
    db: AsyncSession, user_id: str, start: date, end: date, exclude_id: int | None = None
) -> Semester | None:
    """[start, end]와 하루라도 겹치는 같은 사용자의 학기 (exclude_id 학기는 제외)."""
    stmt = select(Semester).where(Semester.user_id == user_id, Semester.start_date <= end, Semester.end_date >= start)
    if exclude_id is not None:
        stmt = stmt.where(Semester.id != exclude_id)
    stmt = stmt.limit(1)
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


async def list_semesters(db: AsyncSession, user_id: str) -> Sequence[Semester]:
    """사용자의 학기, 시작일 최신순."""
    stmt = select(Semester).where(Semester.user_id == user_id).order_by(Semester.start_date.desc(), Semester.id.desc())
    return (await db.execute(stmt)).scalars().all()


async def add(db: AsyncSession, semester: Semester) -> Semester:
    db.add(semester)
    await db.flush()
    return semester


async def get(db: AsyncSession, user_id: str, semester_id: int) -> Semester | None:
    stmt = select(Semester).where(Semester.id == semester_id, Semester.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_open_tasks_outside(
    db: AsyncSession, semester_id: int, start: date, end: date
) -> Sequence[Task]:
    """이 학기 목표의 할 일(todo·partial, 보관 제외) 중 배정된 주(월~일)가 [start, end]와 겹치지 않는 작업."""
    stmt = (
        select(Task)
        .join(Goal, Task.goal_id == Goal.id)
        .where(
            Goal.semester_id == semester_id,
            Task.archived_at.is_(None),
            Task.status.in_(("todo", "partial")),
            Task.week_start.is_not(None),
            # 주의 일요일(week_start + 6)이 시작일 전이거나, 월요일이 종료일 뒤
            or_(Task.week_start < start - timedelta(days=6), Task.week_start > end),
        )
        .order_by(Task.id)
    )
    return (await db.execute(stmt)).scalars().all()
