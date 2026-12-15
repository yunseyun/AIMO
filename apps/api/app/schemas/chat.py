
"""Chat API 요청 및 응답 스키마."""

from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.agents.schemas import NonEmptyString
from app.schemas.conversation import UiBlock
from app.schemas.semester import SemesterUpdate


class ConfirmSemesterAction(BaseModel):
    """2-5a에서 지원하는 명시적 학기 확정. 클라이언트 데이터는 저장 원본이 아니다."""
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["confirm_semester_draft"]
    draft_id: NonEmptyString = Field(max_length=100)


class ConfirmGoalAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["confirm_goal_draft"]
    draft_id: NonEmptyString = Field(max_length=100)


class ReviseGoalAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["revise_goal_draft"]
    draft_id: NonEmptyString = Field(max_length=100)


class ReviseSemesterAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["revise_semester_draft"]
    draft_id: NonEmptyString = Field(max_length=100)
    changes: SemesterUpdate


class RejectOnboardingAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["reject_onboarding_draft"]
    draft_id: NonEmptyString = Field(max_length=100)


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
    action: ConfirmSemesterAction | ConfirmGoalAction | ReviseGoalAction | ReviseSemesterAction | RejectOnboardingAction | None = Field(default=None, discriminator="type")


class ChatResponse(BaseModel):
    """서버가 반환하는 채팅 응답."""

    conversation_id: int = Field(gt=0)
    message_id: int = Field(gt=0)
    content: NonEmptyString

    ui_blocks: list[UiBlock] = Field(
        default_factory=list,
    )


class ChatStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: int | None = Field(default=None, gt=0)
    request_id: UUID


class ChatStartResponse(BaseModel):
    conversation_id: int = Field(gt=0)
    assistant_message: ChatResponse | None = None
