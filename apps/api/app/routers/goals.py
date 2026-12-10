from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.goal import GoalCreate, GoalOut, GoalUpdate, MilestoneCreate, MilestoneOut, RoadmapOut
from app.schemas.task import TaskCreate, TaskOut
from app.services import goal_service, task_service

router = APIRouter(prefix="/goals", tags=["goals"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
async def create_goal(data: GoalCreate, user_id: CurrentUserId, db: Db):
    return await goal_service.create_goal(db, user_id, data)


@router.get("", response_model=list[GoalOut])
async def list_goals(user_id: CurrentUserId, db: Db):
    return await goal_service.list_goals(db, user_id)


@router.get("/{goal_id}", response_model=GoalOut)
async def get_goal(goal_id: int, user_id: CurrentUserId, db: Db):
    return await goal_service.get_goal(db, user_id, goal_id)


@router.get("/{goal_id}/roadmap", response_model=RoadmapOut)
async def get_roadmap(goal_id: int, user_id: CurrentUserId, db: Db):
    return await goal_service.get_roadmap(db, user_id, goal_id)


@router.post("/{goal_id}/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def add_task(goal_id: int, data: TaskCreate, user_id: CurrentUserId, db: Db):
    return await task_service.add_task(db, user_id, goal_id, data)


@router.patch("/{goal_id}", response_model=GoalOut)
async def update_goal(goal_id: int, data: GoalUpdate, user_id: CurrentUserId, db: Db):
    return await goal_service.update_goal(db, user_id, goal_id, data)


@router.post("/{goal_id}/milestones", response_model=MilestoneOut, status_code=status.HTTP_201_CREATED)
async def add_milestone(goal_id: int, data: MilestoneCreate, user_id: CurrentUserId, db: Db):
    return await goal_service.add_milestone(db, user_id, goal_id, data)


@router.post("/{goal_id}/complete", response_model=GoalOut)
async def complete_goal(goal_id: int, user_id: CurrentUserId, db: Db):
    return await goal_service.complete_goal(db, user_id, goal_id)
