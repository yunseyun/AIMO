"""주간·학기 회고 수치 (service-policy 회고 신뢰성, CLAUDE.md 5번 원칙 '없는 수치를 만들지 않는다').
B1은 실행 기록을 집계해 metrics·references를 만들고, B2는 그 근거로 narrative를 쓴다."""

from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.models import ProgressEvent, Task, WeeklyReview
from app.repositories import review_repository, semester_repository, user_repository
from app.schemas.review import (
    CompletionCount, NarrativeIn, ReviewMetrics, ReviewOut, ReviewPeriod, SemesterReviewOut, WeekMetrics,
)
from app.schemas.semester import SemesterOut
from app.services import reward_service
from app.utils.time import today_kst

REVIEW_NOT_FOUND = "회고를 찾을 수 없습니다."
SEMESTER_NOT_FOUND = "학기를 찾을 수 없습니다."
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
        return await create_weekly_review_locked(db, user_id, week_start)


async def create_weekly_review_locked(db, user_id, week_start, *, metrics=None, references=None, narrative=None):
    """Caller owns transaction and user lock. Existing snapshot/reward contract is unchanged."""
    _check_monday(week_start)
    existing = await review_repository.get_by_week(db, user_id, week_start)
    if existing is not None:
        return _out(existing), False
    if metrics is None or references is None:
        rows = await review_repository.list_week_events(db, user_id, week_start, week_start + timedelta(days=6))
        metrics, references = compute_metrics(list(rows))
    review = WeeklyReview(
        user_id=user_id, week_start=week_start, metrics=metrics.model_dump(), references=references,
        narrative=narrative if narrative is not None else (None if references else NO_RECORDS),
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
        await user_repository.lock_user(db, user_id)
        return await set_narrative_locked(db, user_id, review_id, data)


async def set_narrative_locked(db, user_id, review_id, data):
    review = await review_repository.get(db, user_id, review_id)
    if review is None:
        raise NotFoundError(REVIEW_NOT_FOUND)
    review.narrative = data.narrative
    await db.flush()
    return _out(review)


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weekly_series(rows: list[tuple[ProgressEvent, Task]], first_week: date, last_week: date) -> list[WeekMetrics]:
    """실행일이 속한 주로 기록을 나눠 주마다 compute_metrics로 센다 (주간 회고와 같은 규칙). 기록 없는 주는 0. 순수 함수."""
    buckets: dict[date, list[tuple[ProgressEvent, Task]]] = {}
    for event, task in rows:
        buckets.setdefault(_monday(event.performed_on), []).append((event, task))
    series = []
    week = first_week
    while week <= last_week:
        series.append(WeekMetrics(week_start=week, metrics=compute_metrics(buckets.get(week, []))[0]))
        week += timedelta(weeks=1)
    return series


async def get_semester_review(db: AsyncSession, user_id: str, semester_id: int | None) -> SemesterReviewOut:
    """학기 리포트 근거 수치. 저장하지 않고 조회할 때 계산하며 도토리도 지급하지 않는다.
    집계 범위는 학기 시작일부터 min(오늘, 종료일)까지이고, 그 학기 목표의 작업만 센다."""
    today = today_kst()
    async with db.begin():
        if semester_id is None:
            semester = await semester_repository.find_current(db, user_id, today)
        else:
            semester = await semester_repository.get(db, user_id, semester_id)
        if semester is None:
            raise NotFoundError(SEMESTER_NOT_FOUND)
        until = min(today, semester.end_date)
        if until < semester.start_date:
            rows, counted_until = [], None
        else:
            rows = list(await review_repository.list_week_events(
                db, user_id, semester.start_date, until, semester_id=semester.id))
            counted_until = until
        goals, goals_done, milestones, milestones_done = await review_repository.count_completion(
            db, user_id, semester.id)

    metrics, references = compute_metrics(rows)
    weekly = weekly_series(rows, _monday(semester.start_date), _monday(counted_until)) if counted_until else []
    return SemesterReviewOut(
        semester=SemesterOut.model_validate(semester), counted_until=counted_until, metrics=metrics,
        goals=CompletionCount(total=goals, completed=goals_done),
        milestones=CompletionCount(total=milestones, completed=milestones_done),
        weekly=weekly, references=references,
    )
