from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.reward import FeedOut, RewardsOut
from app.services import reward_service

router = APIRouter(prefix="/rewards", tags=["rewards"])


@router.get("", response_model=RewardsOut)
async def get_rewards(user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]):
    return await reward_service.get_rewards(db, user_id)


@router.post("/feed", response_model=FeedOut)
async def feed(user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]):
    """다람쥐에게 도토리 1개 주기. 잔액이 없으면 409."""
    return await reward_service.feed(db, user_id)
