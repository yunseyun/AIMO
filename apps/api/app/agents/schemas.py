
"""AIMO Agent 내부 응답 및 도구 실행 결과 스키마."""

from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from app.schemas.conversation import UiBlock


# ==================================================
# 1. 공통 데이터 타입 및 기본 모델
# ==================================================

NonEmptyString = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        strict=True,
    ),
]


class AgentBaseModel(BaseModel):
    """Agent 스키마의 공통 검증 설정."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )


# ==================================================
# 2. 일반 대화 응답
# ==================================================

class MessageResponse(AgentBaseModel):
    """서버의 일반 대화 또는 확인 질문 응답. UI 블록은 서버에서 구성한다."""

    type: Literal["message"] = "message"
    content: NonEmptyString
    ui_blocks: list[UiBlock] = Field(default_factory=list)


# ==================================================
# 3. 개별 도구 호출
# ==================================================

class ToolCall(AgentBaseModel):
    """LLM이 요청한 개별 도구 호출 정보."""

    call_id: NonEmptyString
    name: NonEmptyString
    arguments: dict[str, Any]


# ==================================================
# 4. 도구 호출 응답
# ==================================================

class ToolCallResponse(AgentBaseModel):
    """LLM이 하나 이상의 도구 실행을 요청한 응답."""

    type: Literal["tool_call"] = "tool_call"

    tool_calls: list[ToolCall] = Field(
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_call_ids(self):
        call_ids = [
            call.call_id
            for call in self.tool_calls
        ]

        if len(call_ids) != len(set(call_ids)):
            raise ValueError(
                "중복된 도구 호출 ID가 존재합니다."
            )

        return self


# ==================================================
# 5. 도구 오류 정보
# ==================================================

class ToolError(AgentBaseModel):
    """도구 실행 또는 검증 실패 정보."""

    code: NonEmptyString
    message: NonEmptyString


# ==================================================
# 6. 도구 실행 결과
# ==================================================

class ToolResult(AgentBaseModel):
    """서버에서 생성하는 도구 실행 결과."""

    call_id: NonEmptyString
    tool_name: NonEmptyString

    status: Literal[
        "success",
        "approval_required",
        "error",
    ]

    data: dict[str, Any] | None = None
    error: ToolError | None = None

    @model_validator(mode="after")
    def validate_result(self):

        if self.status == "success":

            if self.data is None:
                raise ValueError(
                    "성공한 도구는 결과 데이터가 필요합니다."
                )

            if self.error is not None:
                raise ValueError(
                    "성공한 결과에는 오류가 포함될 수 없습니다."
                )

        elif self.status == "approval_required":

            if self.error is not None:
                raise ValueError(
                    "승인 대기 상태에는 오류가 포함될 수 없습니다."
                )

        elif self.status == "error":

            if self.error is None:
                raise ValueError(
                    "실패한 결과에는 오류 정보가 필요합니다."
                )

            if self.data is not None:
                raise ValueError(
                    "실패한 결과에는 성공 데이터가 "
                    "포함될 수 없습니다."
                )

        return self


# ==================================================
# 7. Agent 오류 응답
# ==================================================

class ErrorResponse(AgentBaseModel):
    """Agent 처리 중 발생한 오류 응답."""

    type: Literal["error"] = "error"
    code: NonEmptyString
    message: NonEmptyString


# ==================================================
# 8. Agent 통합 응답 타입
# ==================================================

AgentResponse = Annotated[
    MessageResponse
    | ToolCallResponse
    | ErrorResponse,
    Field(discriminator="type"),
]


AGENT_RESPONSE_ADAPTER = TypeAdapter(
    AgentResponse
)
