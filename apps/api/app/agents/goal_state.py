"""목표 설정 상태 전이 검증 및 대화별 컨텍스트 갱신.

저장소가 아닌 순수 상태 처리 모듈이다. 호출자가 대화별 상태를 관리한다.
"""

from pydantic import Field, model_validator

from .goal_schemas import (
    GoalCandidate, GoalClarificationResponse, GoalClarificationTurn, GoalDraftResponse,
    GoalField, GoalQuestionResponse, GoalSettingResponse, GoalSettingState,
)
from .schemas import AgentBaseModel, ErrorResponse


from .planner_state import PendingPlannerPlan
from .goal_draft import build_goal_draft
class InvalidGoalStateTransition(ValueError):
    """이전 상태와 새 응답이 일관되지 않는 경우."""


GOAL_FIELDS: tuple[GoalField, ...] = (
    "title", "description", "completion_criteria", "deadline",
    "priority", "current_level", "weekly_available_minutes",
)


def _field_state(candidate: GoalCandidate, field: GoalField) -> tuple:
    """값뿐 아니라 명시적 미정/보류 상태도 비교한다."""
    if field == "deadline":
        return candidate.deadline_status, candidate.deadline
    value = getattr(candidate, field)
    if field in candidate.deferred_fields:
        return "deferred", None
    return ("unanswered" if value is None else "specified"), value


def response_state(response: GoalSettingResponse) -> GoalSettingState:
    if isinstance(response, GoalDraftResponse):
        return response.to_state()
    return response.state.model_copy(deep=True)


def validate_goal_transition(
    previous: GoalSettingState,
    response: GoalSettingResponse,
    *,
    message: str,
    clarification_history: list[GoalClarificationTurn] | None = None,
) -> GoalSettingState:
    """기존 정보의 유실 및 근거 없는 기존 값 변경을 거부한다.

    발화 인용 일치 여부는 검증하지만 자연어 의미의 진실성까지 보장하지 않는다.
    """
    new_state = response_state(response)
    if isinstance(response, GoalClarificationResponse):
        if new_state != previous:
            raise InvalidGoalStateTransition("확인 질문에서는 상태를 변경할 수 없습니다.")
        return new_state

    old_by_id = {c.candidate_id: c for c in previous.candidates}
    new_by_id = {c.candidate_id: c for c in new_state.candidates}
    if not old_by_id.keys() <= new_by_id.keys():
        raise InvalidGoalStateTransition("기존 목표 후보가 누락되었습니다.")

    user_messages = [message] + [turn.user_message for turn in (clarification_history or [])]
    corrections = set()
    for correction in response.corrections:
        key = (correction.candidate_id, correction.field)
        if key in corrections:
            raise InvalidGoalStateTransition("중복된 정정 근거입니다.")
        if correction.candidate_id not in old_by_id:
            raise InvalidGoalStateTransition("정정 대상이 기존 후보가 아닙니다.")
        if not any(correction.evidence in text for text in user_messages):
            raise InvalidGoalStateTransition("정정 근거가 현재 또는 미해결 확인 대화의 사용자 발화에 없습니다.")
        corrections.add(key)

    changed = set()
    for candidate_id, old in old_by_id.items():
        new = new_by_id[candidate_id]
        for field in GOAL_FIELDS:
            before = _field_state(old, field)
            after = _field_state(new, field)
            if before == after or before[0] == "unanswered":
                continue
            if after[0] == "unanswered":
                raise InvalidGoalStateTransition("기존 답변을 미응답으로 되돌릴 수 없습니다.")
            changed.add((candidate_id, field))

    if changed != corrections:
        raise InvalidGoalStateTransition("기존 답변 변경과 정정 근거가 일치하지 않습니다.")
    return new_state


class GoalConversationContext(AgentBaseModel):
    """한 대화에 속하는 상태와 직전 질문. 전역 저장하지 않는다."""

    state: GoalSettingState = Field(default_factory=GoalSettingState)
    previous_question: GoalQuestionResponse | GoalClarificationResponse | None = None
    clarification_history: list[GoalClarificationTurn] = Field(default_factory=list)
    draft_presented: bool = False

    pending_plan: PendingPlannerPlan | None = None

    @model_validator(mode="after")
    def validate_context(self):
        if self.previous_question is not None and self.previous_question.state != self.state:
            raise ValueError("직전 질문과 현재 상태가 일치하지 않습니다.")
        if self.clarification_history:
            if not isinstance(self.previous_question, GoalClarificationResponse):
                raise ValueError("미해결 확인 대화에는 직전 확인 질문이 필요합니다.")
            if self.clarification_history[-1].question != self.previous_question.content:
                raise ValueError("확인 대화 기록과 직전 질문이 일치하지 않습니다.")
        if self.draft_presented and (self.previous_question is not None or not self.state.candidates or any(
            candidate.required_missing_fields() for candidate in self.state.candidates
        )):
            raise ValueError("표시된 초안은 완성된 후보 상태가 필요합니다.")

        if self.pending_plan is not None:

            if (
                self.draft_presented
                or self.previous_question is not None
            ):
                raise ValueError(
                    "목표 초안과 계획 초안의 검토 상태가 "
                    "동시에 활성화될 수 없습니다."
                )

            drafts = build_goal_draft(
                self.state
            ).drafts

            if drafts != self.pending_plan.request.goals:

                raise ValueError(
                    "현재 목표와 생성된 계획의 목표가 "
                    "일치하지 않습니다."
                )

        return self


def advance_goal_context(
    context: GoalConversationContext,
    response: GoalSettingResponse | ErrorResponse,
    *,
    message: str,
) -> GoalConversationContext:
    """성공한 응답만 반영하며, 실패하면 직전 질문과 상태를 유지한다."""
    if isinstance(response, ErrorResponse):
        return context.model_copy(deep=True)
    state = validate_goal_transition(
        context.state, response, message=message,
        clarification_history=context.clarification_history,
    )
    question = None
    if isinstance(response, (GoalQuestionResponse, GoalClarificationResponse)):
        question = response.model_copy(deep=True)
    history = []
    if isinstance(response, GoalClarificationResponse):
        history = [turn.model_copy(deep=True) for turn in context.clarification_history]
        history.append(GoalClarificationTurn(user_message=message, question=response.content))
    return GoalConversationContext(state=state, previous_question=question,
                                   clarification_history=history)
