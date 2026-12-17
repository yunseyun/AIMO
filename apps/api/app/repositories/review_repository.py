from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, Milestone, ProgressEvent, Task, WeeklyReview


async def get_by_week(db: AsyncSession, user_id: str, week_start: date) -> WeeklyReview | None:
    stmt = select(WeeklyReview).where(WeeklyReview.user_id == user_id, WeeklyReview.week_start == week_start)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get(db: AsyncSession, user_id: str, review_id: int) -> WeeklyReview | None:
    stmt = select(WeeklyReview).where(WeeklyReview.id == review_id, WeeklyReview.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_week_events(
    db: AsyncSession, user_id: str, start: date, end: date, *, semester_id: int | None = None
) -> Sequence[tuple[ProgressEvent, Task]]:
    """사용자 작업의 실행 기록 중 실행일이 [start, end]인 것 (id 순). semester_id를 주면 그 학기 목표의 작업만."""
    stmt = (
        select(ProgressEvent, Task)
        .join(Task, ProgressEvent.task_id == Task.id)
        .join(Goal, Task.goal_id == Goal.id)
        .where(Goal.user_id == user_id, ProgressEvent.performed_on >= start, ProgressEvent.performed_on <= end)
        .order_by(ProgressEvent.id)
    )
    if semester_id is not None:
        stmt = stmt.where(Goal.semester_id == semester_id)
    return (await db.execute(stmt)).all()


async def count_completion(db: AsyncSession, user_id: str, semester_id: int) -> tuple[int, int, int, int]:
    """학기 목표·마일스톤의 (목표 수, 달성 목표 수, 마일스톤 수, 달성 마일스톤 수). 보관한 항목은 제외한다."""
    goal_row = (await db.execute(
        select(func.count(Goal.id), func.count(Goal.id).filter(Goal.status == "done"))
        .where(Goal.user_id == user_id, Goal.semester_id == semester_id, Goal.archived_at.is_(None))
    )).one()
    ms_row = (await db.execute(
        select(func.count(Milestone.id), func.count(Milestone.id).filter(Milestone.status == "done"))
        .join(Goal, Milestone.goal_id == Goal.id)
        .where(Goal.user_id == user_id, Goal.semester_id == semester_id,
               Goal.archived_at.is_(None), Milestone.archived_at.is_(None))
    )).one()
    return goal_row[0], goal_row[1], ms_row[0], ms_row[1]


async def add(db: AsyncSession, review: WeeklyReview) -> None:
    db.add(review)
    await db.flush()
