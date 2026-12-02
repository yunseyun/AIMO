
"""AIMO Agent 도구 정의 및 인자 스키마."""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Any, Callable

from pydantic import Field, field_validator

from app.agents.schemas import AgentBaseModel


# ==================================================
# 1. 도구 유형 정의
# ==================================================

class ToolType(str, Enum):
    """도구의 실행 정책을 구분한다."""

    READ = "read"
    WRITE = "write"
    APPROVAL_REQUIRED = "approval_required"


# ==================================================
# 2. 공통 주간 인자 스키마
# ==================================================

class WeeklyArguments(AgentBaseModel):
    """주간 단위 도구에 사용되는 공통 인자."""

    week_start: str = Field(
        description="해당 주의 월요일 날짜(YYYY-MM-DD)",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )

    @field_validator("week_start")
    @classmethod
    def validate_week_start(cls, value: str) -> str:

        try:
            parsed_date = date.fromisoformat(value)

        except ValueError:
            raise ValueError(
                "올바른 날짜 형식이 아닙니다."
            ) from None

        if parsed_date.weekday() != 0:
            raise ValueError(
                "week_start는 월요일이어야 합니다."
            )

        return value


# ==================================================
# 3. 주간 작업 조회 인자
# ==================================================

class GetWeeklyTasksArguments(WeeklyArguments):
    """주간 작업 목록 조회에 필요한 인자."""

    pass


# ==================================================
# 4. 주간 가용 시간 변경 인자
# ==================================================

class SetWeeklyAvailabilityArguments(WeeklyArguments):
    """주간 가용 시간 변경에 필요한 인자."""

    available_minutes: int = Field(
        ge=0,
        le=10080,
        description="해당 주에 사용할 수 있는 시간(분)",
    )


# ==================================================
# 5. 재계획 적용 인자
# ==================================================

class ApplyPlanChangeArguments(AgentBaseModel):
    """재계획 적용에 필요한 인자."""

    proposal_id: int = Field(
        gt=0,
        description="적용하려는 재계획 조정안의 ID",
    )


# ==================================================
# 6. 공통 Tool 정의
# ==================================================

@dataclass(frozen=True)
class ToolDefinition:
    """등록되는 개별 도구의 정보."""

    name: str
    description: str
    tool_type: ToolType

    arguments_model: type[AgentBaseModel]

    handler: Callable[..., dict[str, Any]]

    @property
    def requires_approval(self) -> bool:
        """별도의 사용자 승인이 필요한 도구인지 반환한다."""

        return (
            self.tool_type
            == ToolType.APPROVAL_REQUIRED
        )

    def to_function_schema(self) -> dict[str, Any]:
        """Responses API의 Function Calling 형식으로 변환."""

        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": (
                self.arguments_model.model_json_schema()
            ),
            "strict": True,
        }
