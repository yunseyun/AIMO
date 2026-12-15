"""가용 시간·주간 부하 (S-03 7·8번, domain-design 부하 계산 규칙)."""

from collections.abc import Iterable
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import ConflictError, NotFoundError
from app.models import AvailabilityChange, AvailabilityPattern, WeeklyAvailability
from app.repositories import availability_repository as repo
from app.repositories import task_repository, user_repository
from app.schemas.planning import AvailabilityOut, LoadFigures, LoadOut

LOAD_STATUSES = ("todo", "partial")


# ---------- 순수 계산 ----------

def weekly_default_minutes(weekday_minutes: int, weekend_minutes: int) -> int:
    """기본 패턴의 주간 합계 = 5 × 평일 + 2 × 주말."""
    return 5 * weekday_minutes + 2 * weekend_minutes


def remaining_minutes(tasks: Iterable[tuple[int, str, int]]) -> int:
    """(예상 분, 상태, 진행률) 중 todo·partial만 `예상 × (100 − 진행률) / 100`을 합산하고 마지막에 한 번 올림."""
    total_hundredths = sum(est * (100 - pct) for est, status, pct in tasks if status in LOAD_STATUSES)
    return -(-total_hundredths // 100)  # ceil


def compute_load(available: int | None, remaining: int, buffer_percent: int) -> LoadFigures:
    if available is None:
        return LoadFigures(
            available_minutes=None, usable_minutes=None, remaining_minutes=remaining,
            overload_minutes=None, over_available_minutes=None, load_status=None, feasible=None,
        )
    usable = available * (100 - buffer_percent) // 100  # floor
    overload = max(0, remaining - usable)
    over_available = max(0, remaining - available)
    if over_available > 0:
        status = "needs_adjustment"
    elif overload > 0:
        status = "using_buffer"
    else:
        status = "within"
    return LoadFigures(
        available_minutes=available, usable_minutes=usable, remaining_minutes=remaining,
        overload_minutes=overload, over_available_minutes=over_available,
        load_status=status, feasible=over_available == 0,
    )


def _check_monday(week_start: date) -> None:
    from fastapi import HTTPException, status

    if week_start.weekday() != 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "week_start는 월요일 날짜여야 합니다.")


def _out(week_start: date, row: WeeklyAvailability | None) -> AvailabilityOut:
    return AvailabilityOut(
        week_start=week_start,
        available_minutes=row.minutes if row else None,
        source=row.source if row else None,
        confirmed=row.confirmed if row else None,
    )


# ---------- 트랜잭션 안에서 쓰는 내부 함수 (다른 서비스도 사용) ----------

async def get_or_suggest_week(db: AsyncSession, user_id: str, week_start: date) -> WeeklyAvailability | None:
    """그 주의 행. 없으면 지난주 확정값 → 기본 패턴 합계 순으로 제안 행(confirmed=false)을 만든다.
    둘 다 없으면 None(가용 시간 미입력). 제안 행 생성은 계획 버전을 올리지 않는다."""
    row = await repo.get_week(db, user_id, week_start)
    if row is not None:
        return row
    last = await repo.get_week(db, user_id, week_start - timedelta(days=7))
    if last is not None and last.confirmed:
        minutes, source = last.minutes, "last_week"
    else:
        pattern = await repo.get_pattern(db, user_id)
        if pattern is None:
            return None
        minutes, source = weekly_default_minutes(pattern.weekday_minutes, pattern.weekend_minutes), "pattern"
    row = WeeklyAvailability(user_id=user_id, week_start=week_start, minutes=minutes, source=source, confirmed=False)
    await repo.add(db, row)
    return row


async def load_figures(db: AsyncSession, user_id: str, week_start: date) -> tuple[LoadFigures, WeeklyAvailability | None]:
    row = await get_or_suggest_week(db, user_id, week_start)
    tasks = await task_repository.list_week_load_tasks(db, user_id, week_start)
    remaining = remaining_minutes((t.est_minutes, t.status, t.progress_percent) for t in tasks)
    figures = compute_load(row.minutes if row else None, remaining, get_settings().planning_buffer_percent)
    return figures, row


# ---------- API용 서비스 ----------

async def get_load(db: AsyncSession, user_id: str, week_start: date) -> LoadOut:
    _check_monday(week_start)
    async with db.begin():
        figures, row = await load_figures(db, user_id, week_start)
    return LoadOut(
        **figures.model_dump(),
        availability_source=row.source if row else None,
        availability_confirmed=row.confirmed if row else None,
    )


async def get_pattern(db: AsyncSession, user_id: str) -> AvailabilityPattern:
    async with db.begin():
        pattern = await repo.get_pattern(db, user_id)
    if pattern is None:
        raise NotFoundError("기본 가용 시간이 아직 없습니다.")
    return pattern


async def put_pattern(db: AsyncSession, user_id: str, weekday_minutes: int, weekend_minutes: int) -> AvailabilityPattern:
    """기본 패턴만 바꾼다. 이미 만들어진 주차 행은 그대로 둔다."""
    async with db.begin():
        pattern = await repo.get_pattern(db, user_id)
        if pattern is None:
            pattern = AvailabilityPattern(user_id=user_id, weekday_minutes=weekday_minutes, weekend_minutes=weekend_minutes)
            await repo.add(db, pattern)
        else:
            pattern.weekday_minutes, pattern.weekend_minutes = weekday_minutes, weekend_minutes
            await db.flush()
    return pattern


def _snapshot(row: WeeklyAvailability | None) -> dict:
    return {
        "minutes": row.minutes if row else None,
        "source": row.source if row else None,
        "confirmed": row.confirmed if row else None,
    }


async def _log(db, user_id, week_start, kind, before: dict, row: WeeklyAvailability | None) -> AvailabilityChange:
    after = _snapshot(row)
    change = AvailabilityChange(
        user_id=user_id, week_start=week_start, kind=kind,
        before_minutes=before["minutes"], before_source=before["source"], before_confirmed=before["confirmed"],
        after_minutes=after["minutes"], after_source=after["source"], after_confirmed=after["confirmed"],
    )
    await repo.add(db, change)
    if before["minutes"] != after["minutes"]:
        await user_repository.bump_plan_version(db, user_id)
    return change


async def set_availability(db: AsyncSession, user_id: str, week_start: date, minutes: int, source: str) -> AvailabilityOut:
    """[바꿀래](source=user) 또는 대화(source=chat)로 그 주 값을 즉시 확정한다. 기본 패턴은 바꾸지 않는다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await set_availability_locked(db, user_id, week_start, minutes, source)


async def set_availability_locked(db: AsyncSession, user_id: str, week_start: date, minutes: int, source: str) -> AvailabilityOut:
    """호출자가 사용자 잠금 및 트랜잭션을 보유한다."""
    _check_monday(week_start)
    row = await repo.get_week(db, user_id, week_start)
    before = _snapshot(row)
    if row is None:
        row = WeeklyAvailability(user_id=user_id, week_start=week_start, minutes=minutes, source=source, confirmed=True)
        await repo.add(db, row)
    else:
        row.minutes, row.source, row.confirmed = minutes, source, True
        await db.flush()
    await _log(db, user_id, week_start, "set", before, row)
    return _out(week_start, row)


async def confirm_availability(db: AsyncSession, user_id: str, week_start: date) -> AvailabilityOut:
    """[좋아]: 제안값을 출처 그대로 확정한다. 이미 확정이면 그대로 반환한다."""
    _check_monday(week_start)
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        row = await get_or_suggest_week(db, user_id, week_start)
        if row is None:
            raise ConflictError("확인할 가용 시간이 없습니다. 이번 주 가용 시간을 입력해 주세요.")
        if not row.confirmed:
            before = _snapshot(row)
            row.confirmed = True
            await db.flush()
            await _log(db, user_id, week_start, "confirm", before, row)
        return _out(week_start, row)


async def undo_availability(db: AsyncSession, user_id: str, week_start: date) -> AvailabilityOut:
    """[실행 취소]: 그 주의 마지막 변경 직전 값·출처·확인 상태를 복원한다.
    마지막 변경이 없거나 이미 취소된 상태(마지막 이력이 취소)면 409."""
    _check_monday(week_start)
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        target = await repo.latest_change(db, user_id, week_start)
        if target is None or target.kind == "undo" or target.undone_by_id is not None:
            raise ConflictError("되돌릴 가용 시간 변경이 없습니다.")
        row = await repo.get_week(db, user_id, week_start)
        before = _snapshot(row)
        if target.before_minutes is None:
            if row is not None:
                await repo.delete(db, row)
            row = None
        else:
            if row is None:
                row = WeeklyAvailability(user_id=user_id, week_start=week_start, minutes=0, source="user")
                db.add(row)
            row.minutes, row.source, row.confirmed = target.before_minutes, target.before_source, target.before_confirmed
            await db.flush()
        undo = await _log(db, user_id, week_start, "undo", before, row)
        target.undone_by_id = undo.id
        await db.flush()
        return _out(week_start, row)
