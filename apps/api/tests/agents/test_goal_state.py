"""목표 설정 상태 전이 및 다중 턴 테스트. 실제 AI 호출 없음."""

import json
from datetime import date
from unittest.mock import Mock

import pytest

from app.agents.goal_schemas import (
    GOAL_SETTING_RESPONSE_ADAPTER,
    GoalCandidate, GoalClarificationResponse, GoalCorrection,
    GoalDraftResponse, GoalQuestionResponse, GoalSettingState,
)
from app.agents.goal_setting import GoalSettingService
from app.agents.goal_state import (
    GoalConversationContext, InvalidGoalStateTransition,
    advance_goal_context, validate_goal_transition,
)
from app.agents.llm_client import LLMError
from app.agents.prompts.goal_setting import build_goal_setting_messages
from app.agents.schemas import ErrorResponse


REFERENCE_DATE = date(2026, 12, 4)


def candidate(**changes):
    data = {"candidate_id": "candidate-1", "title": "토익 850점"}
    data.update(changes)
    return GoalCandidate(**data)


def state(*candidates):
    return GoalSettingState(candidates=list(candidates))


def question(current, *, field="completion_criteria", target="candidate-1", **kwargs):
    return GoalQuestionResponse(content="다음 정보를 알려 줘.", state=current,
                                candidate_id=target, field=field, **kwargs)


def ready(**changes):
    data = {"completion_criteria": "공식 시험 850점 이상", "deadline_status": "undecided"}
    data.update(changes)
    return candidate(**data)


def correction(field, evidence, target="candidate-1"):
    return GoalCorrection(candidate_id=target, field=field, evidence=evidence)


def transition(old, response, message="사용자 답변"):
    return validate_goal_transition(old, response, message=message)


def test_accumulate_missing_information():
    old = state(candidate())
    updated = state(candidate(completion_criteria="공식 시험 850점 이상"))
    response = question(updated, field="deadline")
    assert transition(old, response) == updated
    assert old.candidates[0].completion_criteria is None


def test_add_candidate_without_losing_existing():
    old = state(candidate())
    updated = state(candidate(), candidate(candidate_id="candidate-2", title="프로젝트 완성"))
    assert transition(old, question(updated)) == updated


@pytest.mark.parametrize("updated", [
    state(),
    state(candidate(candidate_id="changed-id")),
])
def test_existing_candidate_cannot_disappear(updated):
    response = GoalClarificationResponse(content="어떤 목표인가요?", state=updated)
    with pytest.raises(InvalidGoalStateTransition):
        transition(state(candidate()), response)


def test_draft_cannot_drop_existing_candidate():
    old = state(ready(), candidate(candidate_id="candidate-2", title="공모전"))
    response = GoalDraftResponse.from_state(state(ready()), content="초안")
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, response)


@pytest.mark.parametrize("before, after", [
    ({"title": "토익"}, {"title": None}),
    ({"weekly_available_minutes": 0}, {"weekly_available_minutes": None}),
    ({"deadline_status": "undecided"}, {"deadline_status": "unanswered"}),
    ({"deferred_fields": ["priority"]}, {"deferred_fields": []}),
    ({"current_level": "650점"}, {"current_level": None}),
])
def test_existing_information_cannot_reset_to_unanswered(before, after):
    old = state(candidate(**before))
    updated = state(candidate(**after))
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, question(updated))


def test_existing_value_change_requires_evidence():
    old = state(candidate(current_level="650점"))
    updated = state(candidate(current_level="700점"))
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, question(updated), "700점으로 정정할게")


def test_explicit_correction_with_matching_evidence():
    old = state(candidate(current_level="650점"))
    updated = state(candidate(current_level="700점"))
    response = question(updated, corrections=[correction("current_level", "700점이야")])
    assert transition(old, response, "아니, 700점이야") == updated


def test_correction_rejects_fabricated_quote():
    old = state(candidate(current_level="650점"))
    response = question(state(candidate(current_level="700점")),
                        corrections=[correction("current_level", "700점이야")])
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, response, "기한은 아직 미정이야")


def test_correction_cannot_change_additional_field_without_evidence():
    old = state(candidate(current_level="650점", priority="높음"))
    response = question(state(candidate(current_level="700점", priority="낮음")),
                        corrections=[correction("current_level", "700점")])
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, response, "700점으로 정정")


@pytest.mark.parametrize("corrections", [
    [correction("title", "토익")],
    [correction("current_level", "700점", "candidate-2")],
    [correction("current_level", "700점"), correction("current_level", "700점")],
])
def test_invalid_correction_metadata(corrections):
    old = state(candidate(current_level="650점"))
    response = question(state(candidate(current_level="700점")), corrections=corrections)
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, response, "토익 700점")


def test_resolve_deferred_field_with_evidence():
    old = state(candidate(deferred_fields=["priority"]))
    updated = state(candidate(priority="높음"))
    response = question(updated, corrections=[correction("priority", "높게")])
    assert transition(old, response, "우선순위는 높게 할게") == updated


def test_undecided_deadline_correction():
    old = state(ready())
    updated = state(ready(deadline_status="specified", deadline=date(2026, 12, 31)))
    response = GoalDraftResponse(
        content="수정 초안", drafts=GoalDraftResponse.from_state(updated, content="초안").drafts,
        corrections=[correction("deadline", "12월 31일까지")],
    )
    assert transition(old, response, "기한을 12월 31일까지로 정할게") == updated


def test_ambiguous_target_clarification_preserves_state():
    old = state(candidate(), candidate(candidate_id="candidate-2", title="프로젝트"))
    response = GoalClarificationResponse(content="어느 목표의 기한인가요?", state=old)
    parsed = GOAL_SETTING_RESPONSE_ADAPTER.validate_json(response.model_dump_json())
    assert isinstance(parsed, GoalClarificationResponse)
    assert transition(old, parsed) == old
    context = advance_goal_context(GoalConversationContext(state=old), parsed, message="12월 말")
    payload = json.loads(build_goal_setting_messages(
        "프로젝트", context.state, reference_date=REFERENCE_DATE,
        previous_question=context.previous_question,
    )[1]["content"])
    assert payload["previous_question"] == {"type": "goal_clarification", "content": response.content}


def test_clarification_cannot_modify_known_or_new_values():
    old = state(candidate())
    response = GoalClarificationResponse(content="어떤 목표?", state=state(candidate(priority="높음")))
    with pytest.raises(InvalidGoalStateTransition):
        transition(old, response)


def test_context_is_independent_and_copied():
    first, second = GoalConversationContext(), GoalConversationContext()
    updated = advance_goal_context(first, question(state(candidate())), message="토익")
    updated.state.candidates[0].title = "변경"
    assert first.state.candidates == second.state.candidates == []
    assert updated.previous_question.state.candidates[0].title == "토익 850점"


def test_error_keeps_state_and_previous_question():
    previous = question(state(candidate()))
    context = GoalConversationContext(state=previous.state, previous_question=previous)
    llm = Mock()
    llm.generate.side_effect = LLMError("API failure")
    result, next_context = GoalSettingService(llm).run_turn("답변", context, reference_date=REFERENCE_DATE)
    assert isinstance(result, ErrorResponse)
    assert next_context == context
    assert next_context is not context


def test_invalid_transition_is_retried_and_old_state_retained():
    current = state(candidate(current_level="650점"))
    context = GoalConversationContext(state=current)
    invalid = question(state(candidate(current_level="700점")))
    llm = Mock()
    llm.generate.return_value = invalid.model_dump_json()
    result, next_context = GoalSettingService(llm).run_turn("기한은 미정", context, reference_date=REFERENCE_DATE)
    assert result.code == "INVALID_LLM_RESPONSE"
    assert llm.generate.call_count == 2
    assert next_context == context


def test_invalid_transition_retry_can_recover():
    current = state(candidate(current_level="650점"))
    invalid = question(state(candidate(current_level="700점")))
    valid = question(state(candidate(current_level="650점", deadline_status="undecided")))
    llm = Mock()
    llm.generate.side_effect = [invalid.model_dump_json(), valid.model_dump_json()]
    result, next_context = GoalSettingService(llm).run_turn(
        "기한은 미정", GoalConversationContext(state=current), reference_date=REFERENCE_DATE)
    assert result == valid
    assert next_context.state.candidates[0].current_level == "650점"


def test_multi_turn_context_to_draft_then_correction():
    first = question(state(candidate()), field="completion_criteria")
    second = question(state(candidate(completion_criteria="공식 시험 850점 이상")), field="deadline")
    draft = GoalDraftResponse.from_state(state(ready()), content="초안을 확인해 줘")
    corrected = GoalDraftResponse(
        content="수정 초안", drafts=GoalDraftResponse.from_state(
            state(ready(deadline_status="specified", deadline=date(2026, 12, 31))), content="초안").drafts,
        corrections=[correction("deadline", "12월 31일까지")],
    )
    llm = Mock()
    llm.generate.side_effect = [x.model_dump_json() for x in (first, second, draft, corrected)]
    service = GoalSettingService(llm)
    context = GoalConversationContext()
    for message, expected in zip(
        ("토익 850점 받고 싶어", "공식 시험 850점 이상", "아직 미정", "12월 31일까지로 정정할게"),
        (first, second, draft, corrected),
    ):
        response, context = service.run_turn(message, context, reference_date=REFERENCE_DATE)
        assert response == expected
    assert context.previous_question is None
    assert context.state.candidates[0].deadline == date(2026, 12, 31)
    assert context.state.candidates[0].completion_criteria == "공식 시험 850점 이상"
    assert all(d.status == "pending" for d in response.drafts)
    second_payload = json.loads(llm.generate.call_args_list[1].args[0][1]["content"])
    assert second_payload["previous_question"]["field"] == "completion_criteria"
    assert second_payload["previous_state"]["candidates"][0]["title"] == "토익 850점"


def test_clarification_preserves_original_answer_until_target_identified():
    current = state(candidate(), candidate(candidate_id="candidate-2", title="프로젝트"))
    clarification = GoalClarificationResponse(content="어느 목표 기한인가요?", state=current)
    updated = state(candidate(), candidate(candidate_id="candidate-2", title="프로젝트",
                                          deadline_status="specified", deadline=date(2026, 12, 31)))
    next_question = question(updated, field="completion_criteria", target="candidate-2")
    llm = Mock()
    llm.generate.side_effect = [clarification.model_dump_json(), next_question.model_dump_json()]
    service = GoalSettingService(llm)
    _, context = service.run_turn("12월 31일까지", GoalConversationContext(state=current),
                                  reference_date=REFERENCE_DATE)
    assert context.clarification_history[0].user_message == "12월 31일까지"
    result, context = service.run_turn("프로젝트", context, reference_date=REFERENCE_DATE)
    payload = json.loads(llm.generate.call_args.args[0][1]["content"])
    assert payload["clarification_history"][0]["user_message"] == "12월 31일까지"
    assert result == next_question
    assert context.state == updated
    assert context.clarification_history == []


def test_correction_can_quote_unresolved_user_message():
    current = state(ready(deadline_status="specified", deadline=date(2026, 12, 25)),
                    ready(candidate_id="candidate-2", title="프로젝트", completion_criteria="데모 완성"))
    clarification = GoalClarificationResponse(content="어떤 목표를 수정할까요?", state=current)
    context = advance_goal_context(GoalConversationContext(state=current), clarification,
                                   message="기한을 12월 31일로 수정해 줘")
    updated = state(ready(deadline_status="specified", deadline=date(2026, 12, 31)),
                    current.candidates[1])
    response = GoalDraftResponse(content="수정 초안", drafts=GoalDraftResponse.from_state(updated, content="초안").drafts,
                                 corrections=[correction("deadline", "12월 31일로 수정")])
    next_context = advance_goal_context(context, response, message="토익")
    assert next_context.state == updated
    assert next_context.clarification_history == []


def test_error_keeps_unresolved_clarification_history():
    current = state(candidate())
    clarification = GoalClarificationResponse(content="어떤 의미인가요?", state=current)
    context = advance_goal_context(GoalConversationContext(state=current), clarification, message="나중에")
    llm = Mock()
    llm.generate.return_value = "invalid"
    result, next_context = GoalSettingService(llm).run_turn("기한", context, reference_date=REFERENCE_DATE)
    assert result.code == "INVALID_LLM_RESPONSE"
    assert next_context == context
