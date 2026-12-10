from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.goal import MilestoneOut, MilestoneUpdate
from app.services import goal_service

router = APIRouter(prefix="/milestones", tags=["goals"])


@router.patch("/{milestone_id}", response_model=MilestoneOut)
async def update_milestone(
    milestone_id: int, data: MilestoneUpdate, user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]
):
    return await goal_service.update_milestone(db, user_id, milestone_id, data)


@router.post("/{milestone_id}/complete", response_model=MilestoneOut)
async def complete_milestone(
    milestone_id: int, user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]
):
    return await goal_service.complete_milestone(db, user_id, milestone_id)
