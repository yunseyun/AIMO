"""목표 설정 AI의 내부 데이터 및 응답 스키마."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from .schemas import AgentBaseModel, NonEmptyString


DeadlineStatus = Literal["unanswered", "undecided", "specified"]
OptionalGoalField = Literal[
    "description", "priority", "current_level", "weekly_available_minutes"
]
GoalField = Literal[
    "title", "completion_criteria", "deadline", "description",
    "priority", "current_level", "weekly_available_minutes"
]
NonNegativeMinutes = Annotated[int, Field(ge=0)]


class GoalCandidate(AgentBaseModel):
    """대화에서 수집하는 목표 후보. 아직 저장된 목표가 아니다."""

    candidate_id: NonEmptyString
    title: NonEmptyString | None = None
    description: NonEmptyString | None = None
    completion_criteria: NonEmptyString | None = None
    deadline: date | None = None
    deadline_status: DeadlineStatus = "unanswered"
    priority: NonEmptyString | None = None
    current_level: NonEmptyString | None = None
    weekly_available_minutes: NonNegativeMinutes | None = None
    deferred_fields: list[OptionalGoalField] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_candidate(self):
        if (self.deadline_status == "specified") != (self.deadline is not None):
            raise ValueError("기한과 기한 확인 상태가 일치해야 합니다.")
        if len(self.deferred_fields) != len(set(self.deferred_fields)):
            raise ValueError("중복된 답변 보류 필드가 존재합니다.")
        for field in self.deferred_fields:
            if getattr(self, field) is not None:
                raise ValueError("값이 있는 필드는 답변 보류 상태일 수 없습니다.")
        return self

    def missing_fields(self) -> list[GoalField]:
        """아직 답변하지 않은 필드. 모두 필수인 것은 아니다."""
        missing: list[GoalField] = []
        for field in ("title", "completion_criteria", "description", "priority",
                      "current_level", "weekly_available_minutes"):
            if getattr(self, field) is None and field not in self.deferred_fields:
                missing.append(field)
        if self.deadline_status == "unanswered":
            missing.append("deadline")
        return missing

    def required_missing_fields(self) -> list[GoalField]:
        """초안 생성에 필요한 최소 정보 중 누락된 필드."""
        return [field for field in self.missing_fields()
                if field in ("title", "completion_criteria", "deadline")]


class GoalDraft(GoalCandidate):
    """검토 및 수정 가능한 목표 초안. 사용자 승인 전 상태만 허용한다."""

    title: NonEmptyString
    completion_criteria: NonEmptyString
    deadline_status: Literal["undecided", "specified"]
    status: Literal["pending"] = "pending"

    @classmethod
    def from_candidate(cls, candidate: GoalCandidate):
        return cls.model_validate(candidate.model_dump())

    def goal_fields(self) -> dict:
        """저장 계약의 기본 목표 필드만 추출한다. 저장 요청 자체는 아니다."""
        return self.model_dump(mode="json", include={
            "title", "description", "completion_criteria", "deadline"
        })


class GoalSettingState(AgentBaseModel):
    """호출자가 전달하고 관리하는 목표 설정 상태."""

    candidates: list[GoalCandidate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_candidate_ids(self):
        ids = [candidate.candidate_id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("중복된 목표 후보 ID가 존재합니다.")
        return self


class GoalCorrection(AgentBaseModel):
    """기존에 답한 필드를 정정할 때의 모델 제안 및 발화 근거."""

    candidate_id: NonEmptyString
    field: GoalField
    evidence: NonEmptyString


class GoalQuestionResponse(AgentBaseModel):
    """목표 후보의 미응답 정보를 확인하는 질문."""

    type: Literal["goal_question"] = "goal_question"
    content: NonEmptyString
    state: GoalSettingState
    candidate_id: NonEmptyString
    field: GoalField
    corrections: list[GoalCorrection] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_question(self):
        candidate = next((c for c in self.state.candidates
                          if c.candidate_id == self.candidate_id), None)
        if candidate is None:
            raise ValueError("질문 대상 목표 후보가 존재하지 않습니다.")
        if self.field not in candidate.missing_fields():
            raise ValueError("이미 답변하거나 보류한 정보입니다.")
        return self


class GoalDraftResponse(AgentBaseModel):
    """모든 현재 후보가 준비된 경우 반환하는 승인 대기 초안 응답."""

    type: Literal["goal_draft"] = "goal_draft"
    content: NonEmptyString
    drafts: list[GoalDraft] = Field(min_length=1)
    corrections: list[GoalCorrection] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_draft_ids(self):
        ids = [draft.candidate_id for draft in self.drafts]
        if len(ids) != len(set(ids)):
            raise ValueError("중복된 목표 초안 ID가 존재합니다.")
        return self

    @classmethod
    def from_state(cls, state: GoalSettingState, *, content: str):
        return cls(content=content, drafts=[
            GoalDraft.from_candidate(candidate) for candidate in state.candidates
        ])

    def to_state(self) -> GoalSettingState:
        """초안 수정 시 다시 후보 상태로 변환한다."""
        return GoalSettingState(candidates=[
            GoalCandidate.model_validate(draft.model_dump(exclude={"status"}))
            for draft in self.drafts
        ])


class GoalClarificationTurn(AgentBaseModel):
    """아직 해결되지 않은 대상 확인 대화의 한 턴."""

    user_message: NonEmptyString
    question: NonEmptyString


class GoalClarificationResponse(AgentBaseModel):
    """대상 또는 의미가 모호해 상태를 바꾸지 않고 확인하는 질문."""

    type: Literal["goal_clarification"] = "goal_clarification"
    content: NonEmptyString
    state: GoalSettingState


GoalSettingResponse = Annotated[
    GoalQuestionResponse | GoalDraftResponse | GoalClarificationResponse,
    Field(discriminator="type"),
]

GOAL_SETTING_RESPONSE_ADAPTER = TypeAdapter(GoalSettingResponse)
