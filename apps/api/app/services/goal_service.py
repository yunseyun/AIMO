from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Goal, Milestone, Task
from app.schemas import GoalCreate, GoalOut, MilestoneOut, RoadmapOut, TaskOut


def create_goal(db: Session, user_id: int, data: GoalCreate) -> Goal:
    """목표 + 마일스톤 + 작업을 한 트랜잭션으로 저장."""
    for t in data.tasks:
        if t.milestone_index is not None and not (0 <= t.milestone_index < len(data.milestones)):
            raise HTTPException(422, f"milestone_index {t.milestone_index} 가 범위를 벗어났어요")

    goal = Goal(
        user_id=user_id,
        title=data.title,
        description=data.description,
        completion_criteria=data.completion_criteria,
        deadline=data.deadline,
    )
    db.add(goal)
    db.flush()

    milestones = []
    for m in data.milestones:
        ms = Milestone(goal_id=goal.id, title=m.title, month_index=m.month_index)
        db.add(ms)
        milestones.append(ms)
    db.flush()

    for t in data.tasks:
        ms_id = milestones[t.milestone_index].id if t.milestone_index is not None else None
        db.add(
            Task(
                goal_id=goal.id,
                milestone_id=ms_id,
                title=t.title,
                est_minutes=t.est_minutes,
                done_criteria=t.done_criteria,
            )
        )
    db.commit()
    db.refresh(goal)
    return goal


def list_goals(db: Session, user_id: int) -> list[Goal]:
    return list(db.scalars(select(Goal).where(Goal.user_id == user_id).order_by(Goal.id)))


def get_goal(db: Session, user_id: int, goal_id: int) -> Goal:
    goal = db.get(Goal, goal_id)
    if not goal or goal.user_id != user_id:  # 다른 사용자 데이터 접근 차단
        raise HTTPException(404, "목표를 찾을 수 없어요")
    return goal


def get_roadmap(db: Session, user_id: int, goal_id: int) -> RoadmapOut:
    goal = get_goal(db, user_id, goal_id)
    milestones = list(
        db.scalars(select(Milestone).where(Milestone.goal_id == goal.id).order_by(Milestone.month_index, Milestone.id))
    )
    tasks = list(db.scalars(select(Task).where(Task.goal_id == goal.id).order_by(Task.id)))
    by_ms: dict[int | None, list[Task]] = {}
    for t in tasks:
        by_ms.setdefault(t.milestone_id, []).append(t)
    return RoadmapOut(
        goal=GoalOut.model_validate(goal),
        milestones=[
            MilestoneOut(
                id=m.id,
                title=m.title,
                month_index=m.month_index,
                status=m.status,
                tasks=[TaskOut.model_validate(t) for t in by_ms.get(m.id, [])],
            )
            for m in milestones
        ],
        unassigned_tasks=[TaskOut.model_validate(t) for t in by_ms.get(None, [])],
    )
