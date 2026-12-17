"""재계획 조정안 (S-03 9·12번, domain-design 재계획 흐름).
생성 시에는 작업을 바꾸지 않고 영향만 계산한다. 승인하면 버전을 확인하고 작업 변경·이력·버전 증가·상태 전환을 한 트랜잭션으로 처리한다."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import ConflictError, NotFoundError
from app.models import ChangeLog, ChangeProposal, Task
from app.repositories import proposal_repository, task_repository, user_repository
from app.schemas.proposal import (
    ChangeLogOut, Impact, ProposalCreate, ProposalDecision, ProposalHistoryItem, ProposalOut, TaskTitle,
)
from app.services import planning_service
from app.services.task_service import TASK_NOT_FOUND

PROPOSAL_NOT_FOUND = "조정안을 찾을 수 없습니다."
TASK_ARCHIVED = "보관한 작업이에요. 먼저 복원해 주세요."
ADJUSTABLE = ("todo", "partial", "postponed")
TRACKED_FIELDS = ("status", "week_start", "est_minutes")


@dataclass
class _Sim:
    """작업 상태 사본 (영향 계산용). Task와 같은 속성 이름을 쓴다."""

    est_minutes: int
    status: str
    progress_percent: int
    week_start: date | None


def apply_change(task: Task | _Sim, change: dict[str, Any]) -> None:
    """조정 액션 하나를 작업(또는 사본)에 적용한다. 미리보기와 실제 승인에 같은 함수를 쓴다."""
    action = change["action"]
    if action == "postpone":
        task.status, task.week_start = "postponed", None
    elif action == "set_minutes":
        task.est_minutes = change["new_est_minutes"]
    elif action == "assign_week":
        task.week_start = date.fromisoformat(change["week_start"])
        if task.status == "postponed":
            # 미룬 작업 재배정: 진행률 0%면 todo, 1~99%면 partial
            task.status = "partial" if task.progress_percent > 0 else "todo"


def _remaining_for_week(tasks, week_start: date) -> int:
    return planning_service.remaining_minutes(
        (t.est_minutes, t.status, t.progress_percent) for t in tasks if t.week_start == week_start
    )


def _out(p: ChangeProposal) -> ProposalOut:
    return ProposalOut(
        id=p.id, status=p.status, week_start=p.week_start, base_plan_version=p.base_plan_version,
        reason=p.reason, changes=p.changes, impact=Impact.model_validate(p.impact),
    )


async def create_proposal(db: AsyncSession, user_id: str, week_start: date, data: ProposalCreate) -> ProposalOut:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await create_proposal_locked(db, user_id, week_start, data)


async def create_proposal_locked(db: AsyncSession, user_id: str, week_start: date, data: ProposalCreate) -> ProposalOut:
    """기존 사용자 잠금·트랜잭션 안에서 카드와 함께 조정안 생성."""
    changes = [c.to_json() for c in data.changes]
    # 대상 작업 확인 (없거나 다른 사용자 → 404, 완료·건너뜀 → 409)
    targets: dict[int, Task] = {}
    for c in changes:
        task = targets.get(c["task_id"]) or await task_repository.get_task(db, user_id, c["task_id"])
        if task is None:
            raise NotFoundError(TASK_NOT_FOUND)
        if task.archived_at is not None:
            raise ConflictError(TASK_ARCHIVED)
        if task.status not in ADJUSTABLE:
            raise ConflictError("완료했거나 건너뛴 작업은 조정할 수 없습니다.")
        targets[task.id] = task

    current, row = await planning_service.load_figures(db, user_id, week_start)

    # 사본에 변경을 적용해 조정 후 영향을 계산한다 (실제 작업은 그대로)
    week_tasks = await task_repository.list_week_load_tasks(db, user_id, week_start)
    sims = {t.id: _Sim(t.est_minutes, t.status, t.progress_percent, t.week_start) for t in week_tasks}
    for tid, t in targets.items():
        sims.setdefault(tid, _Sim(t.est_minutes, t.status, t.progress_percent, t.week_start))
    for c in changes:
        apply_change(sims[c["task_id"]], c)
    after = planning_service.compute_load(
        row.minutes if row else None, _remaining_for_week(sims.values(), week_start),
        get_settings().planning_buffer_percent,
    )

    proposal = ChangeProposal(
        user_id=user_id, week_start=week_start,
        base_plan_version=await user_repository.get_plan_version(db, user_id),
        reason=data.reason, changes=changes,
        impact={"current": current.model_dump(), "after_proposal": after.model_dump()},
    )
    await proposal_repository.add(db, proposal)
    return _out(proposal)


async def get_proposal(db: AsyncSession, user_id: str, proposal_id: int) -> ProposalOut:
    async with db.begin():
        p = await proposal_repository.get(db, user_id, proposal_id)
    if p is None:
        raise NotFoundError(PROPOSAL_NOT_FOUND)
    return _out(p)


def _json_value(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else v


async def approve(db: AsyncSession, user_id: str, proposal_id: int) -> ProposalDecision:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await approve_locked(db, user_id, proposal_id)


async def approve_locked(db: AsyncSession, user_id: str, proposal_id: int) -> ProposalDecision:
    """호출자가 사용자 잠금 및 트랜잭션을 유지한다."""
    p = await proposal_repository.get(db, user_id, proposal_id)
    if p is None:
        raise NotFoundError(PROPOSAL_NOT_FOUND)
    if p.status == "approved":
        return ProposalDecision(id=p.id, status=p.status)  # 재전송: 최초 결과
    if p.status != "pending":
        raise ConflictError("이미 처리한 조정안입니다.")
    if await user_repository.get_plan_version(db, user_id) != p.base_plan_version:
        raise ConflictError("계획이 바뀌어 새 조정안이 필요해요.")

    logs: list[ChangeLog] = []
    for c in p.changes:
        task = await task_repository.get_task(db, user_id, c["task_id"])
        if task is None:  # 버전이 같으면 일어나지 않지만 방어
            raise ConflictError("계획이 바뀌어 새 조정안이 필요해요.")
        if task.archived_at is not None:
            raise ConflictError(TASK_ARCHIVED)
        before = {f: getattr(task, f) for f in TRACKED_FIELDS}
        apply_change(task, c)
        for f in TRACKED_FIELDS:
            if getattr(task, f) != before[f]:
                logs.append(ChangeLog(proposal_id=p.id, task_id=task.id, field=f,
                                      before=_json_value(before[f]), after=_json_value(getattr(task, f))))
    await proposal_repository.add_all(db, logs)
    await user_repository.bump_plan_version(db, user_id)
    p.status, p.decided_at = "approved", datetime.now(UTC)
    p.approved_plan_version = await user_repository.get_plan_version(db, user_id)
    await db.flush()
    return ProposalDecision(id=p.id, status=p.status)


async def reject(db: AsyncSession, user_id: str, proposal_id: int) -> ProposalDecision:
    """대기 중인 조정안만 닫는다. 이미 기록된 실적·가용 시간과 작업 배정은 그대로다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await reject_locked(db, user_id, proposal_id)


async def reject_locked(db: AsyncSession, user_id: str, proposal_id: int) -> ProposalDecision:
    """호출자가 사용자 잠금 및 트랜잭션을 유지한다."""
    p = await proposal_repository.get(db, user_id, proposal_id)
    if p is None:
        raise NotFoundError(PROPOSAL_NOT_FOUND)
    if p.status == "rejected":
        return ProposalDecision(id=p.id, status=p.status)
    if p.status != "pending":
        raise ConflictError("이미 처리한 조정안입니다.")
    p.status, p.decided_at = "rejected", datetime.now(UTC)
    await db.flush()
    return ProposalDecision(id=p.id, status=p.status)


def _field_value(field: str, v: Any) -> Any:
    """이력의 JSON 값을 작업 필드 값으로 되돌린다."""
    return date.fromisoformat(v) if field == "week_start" and v is not None else v


async def revert(db: AsyncSession, user_id: str, proposal_id: int) -> ProposalDecision:
    """[재계획 되돌리기] (S-03 12번). 승인 이후 계획 버전이 그대로일 때만 변경 전 작업 값을 복원한다.
    복원·계획 버전 증가·되돌리기 이력·상태 전환을 한 트랜잭션으로 처리한다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        p = await proposal_repository.get(db, user_id, proposal_id)
        if p is None:
            raise NotFoundError(PROPOSAL_NOT_FOUND)
        if p.status == "reverted":
            return ProposalDecision(id=p.id, status=p.status)  # 재전송: 최초 결과
        if p.status != "approved":
            raise ConflictError("승인된 조정안만 되돌릴 수 있어요.")
        if p.approved_plan_version is None or (
            await user_repository.get_plan_version(db, user_id) != p.approved_plan_version
        ):
            raise ConflictError("승인 이후 계획이 바뀌어 되돌릴 수 없어요. 최신 계획을 확인해 주세요.")

        applied = [log for log in await proposal_repository.list_logs(db, p.id) if log.kind == "apply"]
        reverts: list[ChangeLog] = []
        for log in reversed(applied):  # 나중에 바꾼 것부터 되돌린다
            task = await task_repository.get_task(db, user_id, log.task_id)
            if task.archived_at is not None:
                raise ConflictError(TASK_ARCHIVED)
            setattr(task, log.field, _field_value(log.field, log.before))
            reverts.append(ChangeLog(proposal_id=p.id, kind="revert", task_id=log.task_id, field=log.field,
                                     before=log.after, after=log.before))
        await proposal_repository.add_all(db, reverts)
        await user_repository.bump_plan_version(db, user_id)
        p.status = "reverted"
        await db.flush()
        return ProposalDecision(id=p.id, status=p.status)


async def list_logs(db: AsyncSession, user_id: str, proposal_id: int) -> list[ChangeLogOut]:
    async with db.begin():
        p = await proposal_repository.get(db, user_id, proposal_id)
        if p is None:
            raise NotFoundError(PROPOSAL_NOT_FOUND)
        return [ChangeLogOut.model_validate(log) for log in await proposal_repository.list_logs(db, p.id)]


def _can_revert(p: ChangeProposal, plan_version: int | None, logs: list[ChangeLogOut],
                info: dict[int, tuple[str, bool]]) -> bool:
    """revert()가 성공할 조건과 같다: 승인 상태, 승인 직후 계획 버전 그대로, 바꾼 작업 중 보관한 것 없음."""
    if p.status != "approved" or p.approved_plan_version is None or p.approved_plan_version != plan_version:
        return False
    return not any(info.get(log.task_id, ("", False))[1] for log in logs if log.kind == "apply")


async def list_proposals(
    db: AsyncSession, user_id: str, *, status: str | None = None, limit: int = 50
) -> list[ProposalHistoryItem]:
    """전체 변경 이력. 내 조정안을 최신순으로, 각 조정안의 이력과 관련 작업 제목을 함께 돌려준다."""
    async with db.begin():
        proposals = await proposal_repository.list_proposals(db, user_id, status, limit)
        logs = await proposal_repository.list_logs_for(db, [p.id for p in proposals])
        task_ids = {c["task_id"] for p in proposals for c in p.changes if c.get("task_id") is not None}
        task_ids |= {log.task_id for log in logs if log.task_id is not None}
        info = await proposal_repository.task_info(db, user_id, task_ids)
        plan_version = await user_repository.get_plan_version(db, user_id) if proposals else None

    logs_by: dict[int, list[ChangeLogOut]] = {}
    for log in logs:
        logs_by.setdefault(log.proposal_id, []).append(ChangeLogOut.model_validate(log))
    items = []
    for p in proposals:
        ids = sorted({c["task_id"] for c in p.changes if c.get("task_id") is not None}
                     | {log.task_id for log in logs_by.get(p.id, []) if log.task_id is not None})
        items.append(ProposalHistoryItem(
            id=p.id, status=p.status, week_start=p.week_start, reason=p.reason, changes=p.changes,
            created_at=p.created_at, decided_at=p.decided_at, logs=logs_by.get(p.id, []),
            tasks=[TaskTitle(id=i, title=info[i][0]) for i in ids if i in info],
            can_revert=_can_revert(p, plan_version, logs_by.get(p.id, []), info),
        ))
    return items
