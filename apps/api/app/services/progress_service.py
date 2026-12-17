"""실행 기록 (S-03 4·5·9·12번). 등록·정정·취소 모두 이벤트를 추가하고 현재 작업 상태를 같은 트랜잭션에서 갱신한다."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, NotFoundError
from app.models import ProgressEvent, Task
from app.repositories import progress_repository, task_repository, user_repository
from app.schemas.progress import CorrectionIn, ProgressIn, ProgressResult, _ProgressFields
from app.schemas.task import TaskOut
from app.services import reward_service
from app.services.task_service import TASK_NOT_FOUND
from app.utils.time import today_kst

EVENT_NOT_FOUND = "실행 기록을 찾을 수 없습니다."
TASK_ARCHIVED = "보관한 작업이에요. 먼저 복원해 주세요."
NOT_LATEST = "이후 기록이 있거나 이미 바뀐 기록이라 정정·취소할 수 없어요. 최신 기록을 확인해 주세요."


def _state(task: Task) -> tuple[str, int, date | None]:
    return task.status, task.progress_percent, task.week_start


def _apply(task: Task, data: _ProgressFields) -> None:
    """보고 내용을 작업 현재 상태에 반영한다."""
    if data.status == "done":
        task.status, task.progress_percent = "done", 100
    elif data.status == "partial":
        task.status, task.progress_percent = "partial", data.percent
    elif data.status == "postponed":
        # 주 배정 해제, 진행률·이력 보존
        task.status, task.week_start = "postponed", None
    else:  # skipped
        task.status = "skipped"


def _restore(task: Task, event: ProgressEvent) -> None:
    task.status, task.progress_percent, task.week_start = event.prev_status, event.prev_percent, event.prev_week_start


async def _owned_task(db: AsyncSession, user_id: str, task_id: int, *, writable: bool = True) -> Task:
    task = await task_repository.get_task(db, user_id, task_id)
    if task is None:
        raise NotFoundError(TASK_NOT_FOUND)
    if writable and task.archived_at is not None:
        raise ConflictError(TASK_ARCHIVED)
    return task


async def _latest_target(db: AsyncSession, task: Task, event_id: int) -> ProgressEvent:
    """정정·취소 대상: 같은 작업의 이벤트이면서 현재 상태를 만든 최신 이벤트여야 한다."""
    target = await progress_repository.get_event(db, task.id, event_id)
    if target is None:
        raise NotFoundError(EVENT_NOT_FOUND)
    latest = await progress_repository.latest_event(db, task.id)
    if latest is None or latest.id != target.id:
        raise ConflictError(NOT_LATEST)
    return target


async def _finish(db, user_id, task: Task, before: tuple, event: ProgressEvent) -> ProgressResult:
    await progress_repository.add(db, event)
    # 완료 여부가 바뀌면 도토리 지급·회수 (같은 트랜잭션)
    await reward_service.on_task_status_change(db, user_id, task, before[0] == "done", event.id)
    if _state(task) != before:
        # 진행률·배정이 바뀌면 부하가 바뀐다
        await user_repository.bump_plan_version(db, user_id)
    await db.flush()
    return ProgressResult(task=TaskOut.model_validate(task), event_id=event.id)


async def record_locked(db: AsyncSession, user_id: str, task_id: int, data: ProgressIn) -> ProgressResult:
    """호출자가 트랜잭션과 사용자 잠금을 가진 상태에서 기존 기록 로직을 재사용한다."""
    task = await _owned_task(db, user_id, task_id)
    before = _state(task)
    _apply(task, data)
    event = ProgressEvent(
        task_id=task.id, kind="record", status=task.status, percent=task.progress_percent,
        note=data.note, reason=data.reason, actual_minutes=data.actual_minutes,
        performed_on=data.performed_on or today_kst(),
        prev_status=before[0], prev_percent=before[1], prev_week_start=before[2],
    )
    return await _finish(db, user_id, task, before, event)


async def record_observation_locked(
    db: AsyncSession, user_id: str, task_id: int, *,
    note: str | None, reason: str | None, actual_minutes: int | None,
    performed_on: date,
) -> ProgressResult:
    """상태를 추측하지 않는 수행 메모. 호출자가 사용자 잠금/트랜잭션을 유지한다.

    기존 이벤트 계약의 적용 후 상태/이전 상태를 동일하게 저장하므로
    미수행 보고가 건너뜀이나 배정 해제로 바뀌지 않는다.
    """
    if note is None and reason is None and actual_minutes is None:
        raise ValueError("기록할 실행 정보가 없습니다.")
    if actual_minutes is not None and actual_minutes < 0:
        raise ValueError("실제 소요 시간은 음수일 수 없습니다.")
    task = await _owned_task(db, user_id, task_id)
    before = _state(task)
    event = ProgressEvent(
        task_id=task.id, kind="record", status=task.status, percent=task.progress_percent,
        note=note, reason=reason, actual_minutes=actual_minutes, performed_on=performed_on,
        prev_status=before[0], prev_percent=before[1], prev_week_start=before[2],
    )
    return await _finish(db, user_id, task, before, event)


async def record(db: AsyncSession, user_id: str, task_id: int, data: ProgressIn) -> ProgressResult:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await record_locked(db, user_id, task_id, data)


async def correct(db: AsyncSession, user_id: str, task_id: int, event_id: int, data: CorrectionIn) -> ProgressResult:
    """원래 기록 직전 상태로 되돌린 뒤 정정 내용을 적용한다. 원래 performed_on은 유지한다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        task = await _owned_task(db, user_id, task_id)
        target = await _latest_target(db, task, event_id)
        before = _state(task)
        _restore(task, target)
        _apply(task, data)
        event = ProgressEvent(
            task_id=task.id, kind="correction", status=task.status, percent=task.progress_percent,
            note=data.note, reason=data.reason, actual_minutes=data.actual_minutes,
            performed_on=target.performed_on, corrects_event_id=target.id,
            prev_status=before[0], prev_percent=before[1], prev_week_start=before[2],
        )
        return await _finish(db, user_id, task, before, event)


async def undo(db: AsyncSession, user_id: str, task_id: int, event_id: int) -> ProgressResult:
    """[실행 취소]: 대상 기록이 대체했던 상태를 다시 적용하고 취소 이벤트를 남긴다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        task = await _owned_task(db, user_id, task_id)
        target = await _latest_target(db, task, event_id)
        before = _state(task)
        _restore(task, target)
        event = ProgressEvent(
            task_id=task.id, kind="undo", status=task.status, percent=task.progress_percent,
            performed_on=target.performed_on, corrects_event_id=target.id,
            prev_status=before[0], prev_percent=before[1], prev_week_start=before[2],
        )
        return await _finish(db, user_id, task, before, event)


async def list_events(db: AsyncSession, user_id: str, task_id: int) -> Sequence[ProgressEvent]:
    async with db.begin():
        task = await _owned_task(db, user_id, task_id, writable=False)
        return await progress_repository.list_events(db, task.id)
