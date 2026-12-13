
"""사용자 메시지를 AI Agent와 연결하는 Chat API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_db
from app.deps import CurrentUserId

from app.agents.async_bridge import run_sync_agent
from app.agents.chat_runtime import build_chat_agent
from app.agents.llm_client import LLMError
from app.agents.schemas import (
    MessageResponse,
    ErrorResponse,
)

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
)

from app.services import conversation_service

from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
)

Db = Annotated[
    AsyncSession,
    Depends(get_db),
]

AppSettings = Annotated[
    Settings,
    Depends(get_settings),
]

HISTORY_LIMIT = 10

# ==================================================
# Chat 메시지 처리
# ==================================================

@router.post("", response_model=ChatResponse)
async def chat(
    data: ChatRequest,
    user_id: CurrentUserId,
    db: Db,
    settings: AppSettings,
):

    conversation_id = data.conversation_id

    # ----------------------------------------------
    # 1. 기존 대화의 소유권 확인
    # ----------------------------------------------


    history: list[dict[str, str]] = []

    if conversation_id is not None:

        previous_messages = (
            await conversation_service.list_messages(
                db,
                user_id,
                conversation_id,
                limit=HISTORY_LIMIT,
            )
        )

        history = [
            {
                "role": msg.role,
                "content": msg.content,
            }
            for msg in previous_messages
        ]


    # ----------------------------------------------
    # 2. AI Agent 생성
    # ----------------------------------------------

    try:

        agent = build_chat_agent(
            db=db,
            user_id=user_id,
            settings=settings,
            history=history,
        )

    except LLMError:

        raise HTTPException(
            status_code=503,
            detail="AI 실행 설정을 확인해 주세요.",
        ) from None

    # ----------------------------------------------
    # 3. AI Agent 실행
    # ----------------------------------------------

    response = await run_sync_agent(
        agent.run,
        data.message,
        user_id=user_id,
    )

    # ----------------------------------------------
    # 4. AI 실행 결과 검증
    # ----------------------------------------------

    if isinstance(response, ErrorResponse):

        llm_error_codes = {
            "LLM_REQUEST_ERROR",
            "LLM_SUMMARY_ERROR",
            "INVALID_LLM_RESPONSE",
            "INVALID_FINAL_RESPONSE",
        }

        status_code = (
            502
            if response.code in llm_error_codes
            else 500
        )

        raise HTTPException(
            status_code=status_code,
            detail=response.message,
        )

    if not isinstance(response, MessageResponse):

        raise HTTPException(
            status_code=500,
            detail="AI 응답 형식이 올바르지 않습니다.",
        )


    # ----------------------------------------------
    # 5. 대화 및 메시지 저장
    # ----------------------------------------------

    try:

        assistant_message = (
            await conversation_service.save_chat_turn(
                db,
                user_id,
                conversation_id,
                user_content=data.message,
                assistant_content=response.content,
            )
        )

    except SQLAlchemyError:

        raise HTTPException(
            status_code=500,
            detail="대화 저장 중 오류가 발생했습니다.",
        ) from None

    # ----------------------------------------------
    # 6. 최종 API 응답 반환
    # ----------------------------------------------

    return ChatResponse(
        conversation_id=(
            assistant_message.conversation_id
        ),
        message_id=assistant_message.id,
        content=response.content,
        ui_blocks=[],
    )
