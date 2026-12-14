from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, ProgressEvent, Task, WeeklyReview


async def get_by_week(db: AsyncSession, user_id: str, week_start: date) -> WeeklyReview | None:
    stmt = select(WeeklyReview).where(WeeklyReview.user_id == user_id, WeeklyReview.week_start == week_start)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get(db: AsyncSession, user_id: str, review_id: int) -> WeeklyReview | None:
    stmt = select(WeeklyReview).where(WeeklyReview.id == review_id, WeeklyReview.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_week_events(
    db: AsyncSession, user_id: str, start: date, end: date
) -> Sequence[tuple[ProgressEvent, Task]]:
    """사용자 작업의 실행 기록 중 실행일이 [start, end]인 것 (id 순)."""
    stmt = (
        select(ProgressEvent, Task)
        .join(Task, ProgressEvent.task_id == Task.id)
        .join(Goal, Task.goal_id == Goal.id)
        .where(Goal.user_id == user_id, ProgressEvent.performed_on >= start, ProgressEvent.performed_on <= end)
        .order_by(ProgressEvent.id)
    )
    return (await db.execute(stmt)).all()


async def add(db: AsyncSession, review: WeeklyReview) -> None:
    db.add(review)
    await db.flush()
