"""B2의 대화 수집 상태를 JSON으로 보존하고 엄격히 복원한다.

확정 가능한 OnboardingDraft의 원본 저장소와는 별도다.
"""
import json
from datetime import date
from typing import Literal

from pydantic import Field

from app.agents.goal_state import GoalConversationContext
from app.agents.schemas import AgentBaseModel
from app.agents.semester_setting import SemesterCollection, SemesterReview
from app.schemas.goal_onboarding import GoalOnboardingDraft


class ChatAgentState(AgentBaseModel):
    schema_version: Literal[1] = 1
    goal_context: GoalConversationContext = Field(default_factory=GoalConversationContext)

    goal_draft: GoalOnboardingDraft | None = None
    goal_semester_id: int | None = None
    onboarding_availability_week: date | None = None
    followup_start_requests: dict[str, int] = Field(default_factory=dict)
    goal_confirmations: dict[str, int] = Field(default_factory=dict)

    semester_collection: SemesterCollection | None = None
    semester_review: SemesterReview | None = None
    start_request_id: str | None = None
    start_message_id: int | None = None
    # 이전 버전과의 호환용 저장 성공 메시지 ID. 확정 상태는 원장이 기준이다.
    semester_confirmations: dict[str, int] = Field(default_factory=dict)

    @classmethod
    def from_storage(cls, payload: dict) -> "ChatAgentState":
        if payload == {}:
            return cls()
        if not isinstance(payload, dict) or type(payload.get("schema_version")) is not int or payload["schema_version"] != 1:
            raise ValueError("지원하지 않는 대화 상태 버전입니다.")
        # strict 모드에서도 날짜 등 JSON 표현을 올바르게 복원한다.
        return cls.model_validate_json(json.dumps(payload, ensure_ascii=False))

    def to_storage(self) -> dict:
        # model_copy(update=...) 등으로 구성한 내부 결과도 저장 직전에 재검증한다.
        return self.model_validate_json(self.model_dump_json()).model_dump(mode="json")
