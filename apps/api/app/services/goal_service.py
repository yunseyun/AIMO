from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, NotFoundError
from app.models import Goal, Milestone, Task
from app.repositories import goal_repository, semester_repository, user_repository
from app.schemas.goal import (
    GoalCreate, GoalOut, GoalUpdate, MilestoneCreate, MilestoneUpdate, MilestoneWithTasks, RoadmapOut,
)
from app.schemas.task import TaskOut
from app.services import reward_service
from app.utils.time import today_kst

GOAL_NOT_FOUND = "목표를 찾을 수 없습니다."


async def _insert_goal_locked(db: AsyncSession, user_id: str, semester_id: int, data: GoalCreate) -> tuple[Goal, list[Task]]:
    """내부 저장 로직. 호출 서비스가 사용자 잠금과 트랜잭션을 소유한다."""
    goal = Goal(
        user_id=user_id,
        semester_id=semester_id,
        title=data.title,
        description=data.description,
        completion_criteria=data.completion_criteria,
        deadline=data.deadline,  # 없으면 NULL. 학기 종료일을 자동으로 넣지 않는다
    )
    await goal_repository.add_all(db, [goal])

    milestones = [
        Milestone(goal_id=goal.id, title=m.title, month_index=m.month_index,
                  completion_criteria=m.completion_criteria)
        for m in data.milestones
    ]
    await goal_repository.add_all(db, milestones)

    tasks = [
        Task(
            goal_id=goal.id,
            milestone_id=milestones[t.milestone_index].id if t.milestone_index is not None else None,
            title=t.title,
            est_minutes=t.est_minutes,
            done_criteria=t.done_criteria,
            week_start=t.week_start,
        )
        for t in data.tasks
    ]
    await goal_repository.add_all(db, tasks)
    return goal, tasks


async def create_goal(db: AsyncSession, user_id: str, data: GoalCreate) -> Goal:
    """기존 단건 API 유지. 목표와 계획을 함께 저장한다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        semester = await semester_repository.find_current(db, user_id, today_kst())
        if semester is None:
            raise ConflictError("목표를 저장할 학기를 먼저 설정하거나 선택해 주세요.")
        goal, tasks = await _insert_goal_locked(db, user_id, semester.id, data)
        if any(t.week_start is not None for t in tasks):
            await user_repository.bump_plan_version(db, user_id)
        return goal


async def list_goals(db: AsyncSession, user_id: str, *, archived: bool = False) -> Sequence[Goal]:
    async with db.begin():
        return await goal_repository.list_goals(db, user_id, archived=archived)


async def get_goal(db: AsyncSession, user_id: str, goal_id: int) -> Goal:
    async with db.begin():
        goal = await goal_repository.get_goal(db, user_id, goal_id)
    if goal is None:
        raise NotFoundError(GOAL_NOT_FOUND)
    return goal


async def get_roadmap(db: AsyncSession, user_id: str, goal_id: int, *, include_archived: bool = False) -> RoadmapOut:
    async with db.begin():
        goal = await goal_repository.get_goal(db, user_id, goal_id)
        if goal is None:
            raise NotFoundError(GOAL_NOT_FOUND)
        milestones = await goal_repository.list_milestones(db, goal.id, include_archived=include_archived)
        tasks = await goal_repository.list_tasks(db, goal.id, include_archived=include_archived)

    by_milestone: dict[int, list[TaskOut]] = {m.id: [] for m in milestones}
    unassigned: list[TaskOut] = []
    for t in tasks:
        out = TaskOut.model_validate(t)
        by_milestone.get(t.milestone_id, unassigned).append(out)

    return RoadmapOut(
        goal=GoalOut.model_validate(goal),
        milestones=[
            MilestoneWithTasks(
                id=m.id, goal_id=m.goal_id, title=m.title, month_index=m.month_index,
                completion_criteria=m.completion_criteria, status=m.status, completed_at=m.completed_at,
                archived_at=m.archived_at,
                tasks=by_milestone[m.id],
            )
            for m in milestones
        ],
        unassigned_tasks=unassigned,
    )


MILESTONE_NOT_FOUND = "마일스톤을 찾을 수 없습니다."


async def update_goal(db: AsyncSession, user_id: str, goal_id: int, data: GoalUpdate) -> Goal:
    """제목·설명·달성 기준만 수정한다 (의미가 바뀌는 수정은 B2가 사용자 확인 후 요청)."""
    async with db.begin():
        goal = await goal_repository.get_goal(db, user_id, goal_id)
        if goal is None:
            raise NotFoundError(GOAL_NOT_FOUND)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(goal, field, value)
        await db.flush()
        return goal


async def add_milestone(db: AsyncSession, user_id: str, goal_id: int, data: MilestoneCreate) -> Milestone:
    async with db.begin():
        goal = await goal_repository.get_goal(db, user_id, goal_id)
        if goal is None:
            raise NotFoundError(GOAL_NOT_FOUND)
        if goal.archived_at is not None:
            raise ConflictError("보관한 목표예요. 먼저 복원해 주세요.")
        milestone = Milestone(goal_id=goal.id, title=data.title, month_index=data.month_index,
                              completion_criteria=data.completion_criteria)
        await goal_repository.add_all(db, [milestone])
        return milestone


async def update_milestone(db: AsyncSession, user_id: str, milestone_id: int, data: MilestoneUpdate) -> Milestone:
    async with db.begin():
        milestone = await goal_repository.get_milestone(db, user_id, milestone_id)
        if milestone is None:
            raise NotFoundError(MILESTONE_NOT_FOUND)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(milestone, field, value)
        await db.flush()
        return milestone


async def complete_milestone(db: AsyncSession, user_id: str, milestone_id: int) -> Milestone:
    """사용자가 월별 결과물 완성을 확인한다 (S-03 6번). 이미 달성했으면 기록을 바꾸지 않고 그대로 반환한다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        milestone = await goal_repository.get_milestone(db, user_id, milestone_id)
        if milestone is None:
            raise NotFoundError(MILESTONE_NOT_FOUND)
        if milestone.status != "done":
            milestone.status, milestone.completed_at = "done", datetime.now(UTC)
            await reward_service.grant_achievement(db, user_id, "milestone", milestone.id)
            await db.flush()
        return milestone


async def _complete_goal_locked(db: AsyncSession, user_id: str, goal: Goal) -> int:
    """Caller has verified ownership and holds the user lock/transaction."""
    if goal.status == "done":
        return 0
    goal.status, goal.completed_at = "done", datetime.now(UTC)
    acorns = await reward_service.grant_achievement(db, user_id, "goal", goal.id)
    await db.flush()
    return acorns


async def complete_goal(db: AsyncSession, user_id: str, goal_id: int) -> Goal:
    """Existing endpoint: user confirms achievement; duplicate calls are idempotent."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        goal = await goal_repository.get_goal(db, user_id, goal_id)
        if goal is None:
            raise NotFoundError(GOAL_NOT_FOUND)
        await _complete_goal_locked(db, user_id, goal)
        return goal
