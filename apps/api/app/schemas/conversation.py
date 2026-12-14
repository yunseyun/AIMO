from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UtcDatetime

# api-spec "POST /chat 응답 계약"의 ui.type 목록. 프론트는 이 타입만 미리 만든 컴포넌트로 렌더링한다
UiBlockType = Literal[
    "goal_card", "roadmap", "task_card", "replan_card", "memory_panel", "review_panel", "calendar_view"
]


class UiBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: UiBlockType
    ref: dict[str, Any] = {}


class MessageCreate(BaseModel):
    """B2가 서비스 함수로 메시지를 저장할 때 쓰는 입력 (HTTP 경로 없음)."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)
    ui_blocks: list[UiBlock] = []


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    content: str
    ui_blocks: list[dict[str, Any]]
    created_at: UtcDatetime
