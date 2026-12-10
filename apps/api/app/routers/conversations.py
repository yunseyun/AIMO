from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.conversation import ConversationOut, MessageOut
from app.services import conversation_service

router = APIRouter(prefix="/conversations", tags=["conversations"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[ConversationOut])
async def list_conversations(user_id: CurrentUserId, db: Db):
    return await conversation_service.list_conversations(db, user_id)


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(conversation_id: int, user_id: CurrentUserId, db: Db):
    return await conversation_service.list_messages(db, user_id, conversation_id)
