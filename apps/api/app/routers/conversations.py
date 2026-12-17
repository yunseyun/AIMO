from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.conversation import ConversationOut, MessageOut, OnboardingDraftStatusOut
from app.services import conversation_service

router = APIRouter(prefix="/conversations", tags=["conversations"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[ConversationOut])
async def list_conversations(user_id: CurrentUserId, db: Db):
    return await conversation_service.list_conversations(db, user_id)


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(conversation_id: int, user_id: CurrentUserId, db: Db):
    return await conversation_service.list_messages(db, user_id, conversation_id)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: int, user_id: CurrentUserId, db: Db):
    await conversation_service.delete_conversation(db, user_id, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/drafts/{draft_id}", response_model=OnboardingDraftStatusOut)
async def get_onboarding_draft(conversation_id: int, draft_id: str, user_id: CurrentUserId, db: Db):
    return await conversation_service.get_onboarding_draft_status(db, user_id, conversation_id, draft_id)
