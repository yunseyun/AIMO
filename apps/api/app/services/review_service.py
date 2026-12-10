"""주간 회고 수치 (service-policy 회고 신뢰성, CLAUDE.md 5번 원칙 '없는 수치를 만들지 않는다').
B1은 실행 기록을 집계해 metrics·references를 만들고, B2는 그 근거로 narrative를 쓴다."""

from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.models import ProgressEvent, Task, WeeklyReview
from app.repositories import review_repository, user_repository
from app.schemas.review import NarrativeIn, ReviewMetrics, ReviewOut, ReviewPeriod
from app.services import reward_service

REVIEW_NOT_FOUND = "회고를 찾을 수 없습니다."
NO_RECORDS = "이번 주에는 판단할 실행 기록이 부족해요."
_COUNT_KEY = {
    "done": "completed_task_count",
    "partial": "partial_task_count",
    "postponed": "postponed_task_count",
    "skipped": "skipped_task_count",
}


def compute_metrics(rows: list[tuple[ProgressEvent, Task]]) -> tuple[ReviewMetrics, list[dict]]:
    """작업마다 그 주 실행일의 최신 기록(정정·취소 반영)으로 상태를 정해 센다.
    취소로 todo가 된 작업은 세지 않는다. 순수 함수."""
    latest: dict[int, tuple[ProgressEvent, Task]] = {}
    for event, task in rows:  # id 순이라 마지막 값이 최신
        latest[task.id] = (event, task)

    counts = dict.fromkeys(_COUNT_KEY.values(), 0)
    done_minutes = 0
    references: list[dict] = []
    for task_id in sorted(latest):
        event, task = latest[task_id]
        key = _COUNT_KEY.get(event.status)
        if key is None:
            continue
        counts[key] += 1
        if event.status == "done":
            done_minutes += task.est_minutes
        references.append({"task_id": task_id, "event_id": event.id})
    return ReviewMetrics(**counts, completed_est_minutes=done_minutes), references


def _out(r: WeeklyReview) -> ReviewOut:
    return ReviewOut(
        id=r.id,
        period=ReviewPeriod(week_start=r.week_start, week_end=r.week_start + timedelta(days=6)),
        metrics=ReviewMetrics.model_validate(r.metrics),
        narrative=r.narrative,
        references=r.references,
    )


def _check_monday(week_start: date) -> None:
    if week_start.weekday() != 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "week_start는 월요일 날짜여야 합니다.")


async def create_weekly_review(db: AsyncSession, user_id: str, week_start: date) -> tuple[ReviewOut, bool]:
    """그 주 회고를 만든다. 이미 있으면 기존 회고를 그대로 돌려준다 (created=False).
    처음 만들 때 회고 도토리 3개를 지급한다 (사용자·주차별 1회)."""
    _check_monday(week_start)
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        existing = await review_repository.get_by_week(db, user_id, week_start)
        if existing is not None:
            return _out(existing), False
        rows = await review_repository.list_week_events(db, user_id, week_start, week_start + timedelta(days=6))
        metrics, references = compute_metrics(list(rows))
        review = WeeklyReview(
            user_id=user_id, week_start=week_start, metrics=metrics.model_dump(), references=references,
            narrative=None if references else NO_RECORDS,
        )
        await review_repository.add(db, review)
        await reward_service.grant_achievement(db, user_id, "weekly_review", review.id)
        return _out(review), True


async def get_weekly_review(db: AsyncSession, user_id: str, week_start: date) -> ReviewOut:
    _check_monday(week_start)
    async with db.begin():
        review = await review_repository.get_by_week(db, user_id, week_start)
    if review is None:
        raise NotFoundError(REVIEW_NOT_FOUND)
    return _out(review)


async def set_narrative(db: AsyncSession, user_id: str, review_id: int, data: NarrativeIn) -> ReviewOut:
    """B2용. metrics·references를 근거로 쓴 회고 문장을 저장한다. 수치는 바꾸지 않는다."""
    async with db.begin():
        review = await review_repository.get(db, user_id, review_id)
        if review is None:
            raise NotFoundError(REVIEW_NOT_FOUND)
        review.narrative = data.narrative
        await db.flush()
        return _out(review)
