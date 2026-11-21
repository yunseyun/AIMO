from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Goal, ProgressEvent, Task
from app.schemas import ProgressIn


def get_user_task(db: Session, user_id: int, task_id: int) -> Task:
    task = db.get(Task, task_id)
    goal = db.get(Goal, task.goal_id) if task else None
    if not task or not goal or goal.user_id != user_id:
        raise HTTPException(404, "작업을 찾을 수 없어요")
    return task


def record_progress(db: Session, user_id: int, task_id: int, data: ProgressIn) -> tuple[Task, ProgressEvent]:
    """완료/부분 완료/미루기/건너뛰기를 저장. 이벤트와 작업 상태를 한 트랜잭션으로 갱신."""
    task = get_user_task(db, user_id, task_id)

    if data.status == "done":
        percent = 100
    elif data.status == "partial":
        percent = data.percent if data.percent is not None else 50
    else:  # postponed / skipped : 진행률은 유지
        percent = task.progress_percent

    task.status = data.status
    task.progress_percent = percent
    event = ProgressEvent(
        user_id=user_id,
        task_id=task.id,
        status=data.status,
        percent=percent,
        note=data.note,
        reason=data.reason,
    )
    db.add(event)
    db.commit()
    db.refresh(task)
    db.refresh(event)
    return task, event
