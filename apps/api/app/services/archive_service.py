"""목표·마일스톤·작업 보관·복원 (S-03 12번, PR #21 초안).

- 보관은 지우지 않고 숨긴다. 목록·로드맵·주간 작업·부하 계산에서 빠지고 실행 기록·변경 이력은 남는다.
- 상위 항목을 보관하면 아직 보관하지 않은 하위 항목도 같은 묶음(archive_group_id)으로 보관한다.
  복원하면 그 묶음만 되살린다. 이전에 따로 보관한 항목은 그대로 둔다.
- 주에 배정된 할 일(todo·partial)이 보관·복원되면 부하가 바뀌므로 계획 버전을 올린다.
- 이미 지급한 도토리는 회수하지 않는다 (보관은 완료 취소가 아니다).
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, NotFoundError
from app.models import Goal, Milestone, Task
from app.repositories import goal_repository, task_repository, user_repository
from app.services.goal_service import GOAL_NOT_FOUND, MILESTONE_NOT_FOUND
from app.services.task_service import TASK_NOT_FOUND

TASK_ARCHIVED = "보관한 작업이에요. 먼저 복원해 주세요."
GOAL_ARCHIVED = "보관한 목표예요. 먼저 복원해 주세요."
MILESTONE_ARCHIVED = "보관한 마일스톤이에요. 먼저 복원해 주세요."
PARENT_ARCHIVED = "상위 목표나 마일스톤이 보관돼 있어요. 상위 항목을 먼저 복원해 주세요."


def _affects_load(tasks: Iterable[Task]) -> bool:
    return any(t.week_start is not None and t.status in ("todo", "partial") for t in tasks)


def _archive(items: Iterable[Goal | Milestone | Task], group: str, now: datetime) -> list:
    changed = [i for i in items if i.archived_at is None]
    for i in changed:
        i.archived_at, i.archive_group_id = now, group
    return changed


def _restore(items: Iterable[Goal | Milestone | Task], group: str | None) -> list:
    changed = [i for i in items if i.archived_at is not None and i.archive_group_id == group]
    for i in changed:
        i.archived_at, i.archive_group_id = None, None
    return changed


async def _finish(db: AsyncSession, user_id: str, tasks: list[Task]) -> None:
    if _affects_load(tasks):
        await user_repository.bump_plan_version(db, user_id)
    await db.flush()


async def _goal(db, user_id, goal_id) -> Goal:
    goal = await goal_repository.get_goal(db, user_id, goal_id)
    if goal is None:
        raise NotFoundError(GOAL_NOT_FOUND)
    return goal


async def _milestone(db, user_id, milestone_id) -> Milestone:
    milestone = await goal_repository.get_milestone(db, user_id, milestone_id)
    if milestone is None:
        raise NotFoundError(MILESTONE_NOT_FOUND)
    return milestone


async def _task(db, user_id, task_id) -> Task:
    task = await task_repository.get_task(db, user_id, task_id)
    if task is None:
        raise NotFoundError(TASK_NOT_FOUND)
    return task


async def archive_goal(db: AsyncSession, user_id: str, goal_id: int) -> Goal:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        goal = await _goal(db, user_id, goal_id)
        if goal.archived_at is not None:
            return goal
        group, now = uuid.uuid4().hex, datetime.now(UTC)
        _archive([goal], group, now)
        _archive(await goal_repository.list_milestones(db, goal.id), group, now)
        tasks = _archive(await goal_repository.list_tasks(db, goal.id), group, now)
        await _finish(db, user_id, tasks)
        return goal


async def restore_goal(db: AsyncSession, user_id: str, goal_id: int) -> Goal:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        goal = await _goal(db, user_id, goal_id)
        if goal.archived_at is None:
            return goal
        group = goal.archive_group_id
        _restore([goal], group)
        _restore(await goal_repository.list_milestones(db, goal.id, include_archived=True), group)
        tasks = _restore(await goal_repository.list_tasks(db, goal.id, include_archived=True), group)
        await _finish(db, user_id, tasks)
        return goal


async def archive_milestone(db: AsyncSession, user_id: str, milestone_id: int) -> Milestone:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        milestone = await _milestone(db, user_id, milestone_id)
        if milestone.archived_at is not None:
            return milestone
        group, now = uuid.uuid4().hex, datetime.now(UTC)
        _archive([milestone], group, now)
        tasks = _archive(await goal_repository.list_tasks(db, milestone.goal_id, milestone_id=milestone.id), group, now)
        await _finish(db, user_id, tasks)
        return milestone


async def restore_milestone(db: AsyncSession, user_id: str, milestone_id: int) -> Milestone:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        milestone = await _milestone(db, user_id, milestone_id)
        if milestone.archived_at is None:
            return milestone
        if (await _goal(db, user_id, milestone.goal_id)).archived_at is not None:
            raise ConflictError(PARENT_ARCHIVED)
        group = milestone.archive_group_id
        _restore([milestone], group)
        tasks = _restore(
            await goal_repository.list_tasks(db, milestone.goal_id, include_archived=True, milestone_id=milestone.id),
            group,
        )
        await _finish(db, user_id, tasks)
        return milestone


async def archive_task(db: AsyncSession, user_id: str, task_id: int) -> Task:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        task = await _task(db, user_id, task_id)
        if task.archived_at is not None:
            return task
        tasks = _archive([task], uuid.uuid4().hex, datetime.now(UTC))
        await _finish(db, user_id, tasks)
        return task


async def restore_task(db: AsyncSession, user_id: str, task_id: int) -> Task:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        task = await _task(db, user_id, task_id)
        if task.archived_at is None:
            return task
        parent_archived = (await _goal(db, user_id, task.goal_id)).archived_at is not None or (
            task.milestone_id is not None
            and (await _milestone(db, user_id, task.milestone_id)).archived_at is not None
        )
        if parent_archived:
            raise ConflictError(PARENT_ARCHIVED)
        tasks = _restore([task], task.archive_group_id)
        await _finish(db, user_id, tasks)
        return task
