from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.reward import RewardsOut
from app.services import reward_service

router = APIRouter(prefix="/rewards", tags=["rewards"])


@router.get("", response_model=RewardsOut)
async def get_rewards(user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]):
    return await reward_service.get_rewards(db, user_id)
