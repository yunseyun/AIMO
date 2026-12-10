from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.user import MeOut
from app.services import user_service

router = APIRouter(tags=["users"])


@router.get("/me", response_model=MeOut)
async def get_me(user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]):
    return await user_service.get_me(db, user_id)
