"""재계획: 제안 생성(pending) → 승인 시에만 DB 반영 + 변경 이력.

원칙: 승인 전에는 Task/Constraint를 절대 바꾸지 않는다.
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChangeLog, ChangeProposal, Constraint, Task
from app.schemas import ProposalCreate
from app.services import planning_service as planning


def _apply_to_state(state: dict[int, dict], changes: list[dict]) -> dict[int, dict]:
    new_state = {k: dict(v) for k, v in state.items()}
    for ch in changes:
        s = new_state[ch["task_id"]]
        if ch["action"] == "postpone":
            s["status"] = "postponed"
        elif ch["action"] == "set_minutes":
            s["est"] = ch["new_est_minutes"]
    return new_state


def create_proposal(db: Session, user_id: int, data: ProposalCreate) -> ChangeProposal:
    state = planning.snapshot(db, user_id)
    changes = [c.model_dump() for c in data.changes]

    for ch in changes:
        if ch["task_id"] not in state:  # 내 작업만 대상
            raise HTTPException(404, f"작업 {ch['task_id']} 를 찾을 수 없어요")
        if ch["action"] == "set_minutes" and not ch.get("new_est_minutes"):
            raise HTTPException(422, "set_minutes 에는 new_est_minutes 가 필요해요")

    available, buffer = planning.get_availability(db, user_id)
    new_available = data.new_available_minutes if data.new_available_minutes is not None else available

    impact = {
        "current": planning.load_from_state(state, available, buffer),
        "after_availability_change": planning.load_from_state(state, new_available, buffer),
        "after_proposal": planning.load_from_state(_apply_to_state(state, changes), new_available, buffer),
    }
    proposal = ChangeProposal(
        user_id=user_id,
        reason=data.reason,
        changes=changes,
        new_available_minutes=data.new_available_minutes,
        impact=impact,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


def get_proposal(db: Session, user_id: int, proposal_id: int) -> ChangeProposal:
    p = db.get(ChangeProposal, proposal_id)
    if not p or p.user_id != user_id:
        raise HTTPException(404, "조정안을 찾을 수 없어요")
    return p


def approve(db: Session, user_id: int, proposal_id: int) -> ChangeProposal:
    p = get_proposal(db, user_id, proposal_id)
    if p.status != "pending":
        raise HTTPException(409, f"이미 {p.status} 처리된 조정안이에요")

    try:
        for ch in p.changes:
            task = db.get(Task, ch["task_id"])
            if ch["action"] == "postpone":
                db.add(ChangeLog(proposal_id=p.id, task_id=task.id, field="status", before=task.status, after="postponed"))
                task.status = "postponed"
            elif ch["action"] == "set_minutes":
                db.add(
                    ChangeLog(
                        proposal_id=p.id, task_id=task.id, field="est_minutes",
                        before=str(task.est_minutes), after=str(ch["new_est_minutes"]),
                    )
                )
                task.est_minutes = ch["new_est_minutes"]

        if p.new_available_minutes is not None:
            before, buffer = planning.get_availability(db, user_id)
            db.add(ChangeLog(proposal_id=p.id, task_id=None, field="available_minutes", before=str(before), after=str(p.new_available_minutes)))
            db.add(Constraint(user_id=user_id, available_minutes=p.new_available_minutes, buffer_ratio=buffer))

        p.status = "approved"
        p.decided_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()  # 작업 변경 + 이력 + 상태가 한 트랜잭션
    except Exception:
        db.rollback()
        raise
    db.refresh(p)
    return p


def reject(db: Session, user_id: int, proposal_id: int) -> ChangeProposal:
    p = get_proposal(db, user_id, proposal_id)
    if p.status != "pending":
        raise HTTPException(409, f"이미 {p.status} 처리된 조정안이에요")
    p.status = "rejected"
    p.decided_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(p)
    return p


def list_change_logs(db: Session, user_id: int, proposal_id: int) -> list[ChangeLog]:
    get_proposal(db, user_id, proposal_id)
    return list(db.scalars(select(ChangeLog).where(ChangeLog.proposal_id == proposal_id).order_by(ChangeLog.id)))
