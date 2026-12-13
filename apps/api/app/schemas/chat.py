
"""Chat API 요청 및 응답 스키마."""

from pydantic import BaseModel, ConfigDict, Field

from app.agents.schemas import NonEmptyString
from app.schemas.conversation import UiBlock


class ChatRequest(BaseModel):
    """사용자가 보내는 채팅 요청."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    conversation_id: int | None = Field(
        default=None,
        gt=0,
    )

    message: NonEmptyString


class ChatResponse(BaseModel):
    """서버가 반환하는 채팅 응답."""

    conversation_id: int = Field(gt=0)
    message_id: int = Field(gt=0)
    content: NonEmptyString

    ui_blocks: list[UiBlock] = Field(
        default_factory=list,
    )
