"""일정/가용 시간 계산. 순수 계산 함수 + 조회 함수.

AI(LLM)가 아니라 코드가 계산한다. 가용 시간을 모르면 검증 불가(None)로 표시한다.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Constraint, Goal, Task

ACTIVE_STATUSES = ("todo", "partial")
DEFAULT_BUFFER = 0.2


def remaining_minutes(est: int, percent: int) -> int:
    return round(est * (100 - percent) / 100)


def load_from_state(state: dict[int, dict], available: int | None, buffer: float) -> dict:
    """state: {task_id: {"est": int, "pct": int, "status": str}}"""
    remaining = sum(
        remaining_minutes(s["est"], s["pct"]) for s in state.values() if s["status"] in ACTIVE_STATUSES
    )
    if available is None:
        return {
            "available_minutes": None,
            "usable_minutes": None,
            "remaining_minutes": remaining,
            "overload_minutes": None,
            "feasible": None,
        }
    usable = round(available * (1 - buffer))
    overload = max(0, remaining - usable)
    return {
        "available_minutes": available,
        "usable_minutes": usable,
        "remaining_minutes": remaining,
        "overload_minutes": overload,
        "feasible": overload == 0,
    }


def get_availability(db: Session, user_id: int) -> tuple[int | None, float]:
    c = db.scalars(
        select(Constraint).where(Constraint.user_id == user_id).order_by(Constraint.id.desc())
    ).first()
    return (c.available_minutes, c.buffer_ratio) if c else (None, DEFAULT_BUFFER)


def set_availability(db: Session, user_id: int, minutes: int, buffer: float = DEFAULT_BUFFER) -> Constraint:
    c = Constraint(user_id=user_id, available_minutes=minutes, buffer_ratio=buffer)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def user_tasks(db: Session, user_id: int) -> list[Task]:
    return list(
        db.scalars(select(Task).join(Goal, Task.goal_id == Goal.id).where(Goal.user_id == user_id).order_by(Task.id))
    )


def snapshot(db: Session, user_id: int) -> dict[int, dict]:
    return {
        t.id: {"est": t.est_minutes, "pct": t.progress_percent, "status": t.status}
        for t in user_tasks(db, user_id)
    }


def current_load(db: Session, user_id: int) -> dict:
    available, buffer = get_availability(db, user_id)
    return load_from_state(snapshot(db, user_id), available, buffer)
