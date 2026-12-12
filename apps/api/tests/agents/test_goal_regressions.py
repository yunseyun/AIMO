"""STEP 7에서 발견한 문제에 대한 오프라인 회귀 검사."""
import json
import logging
from datetime import date
from unittest.mock import Mock

from app.agents.goal_router import GoalRouter
from app.agents.goal_schemas import GoalDraftResponse, GoalQuestionResponse, GoalSettingState
from app.agents.goal_setting import GoalSettingService, parse_goal_setting_response
from app.agents.goal_state import GoalConversationContext
from app.agents.prompts.goal_setting import GOAL_SETTING_PROMPT
from app.agents.schemas import ErrorResponse

DATE = date(2026, 12, 4)


def examples():
    return [line.strip() for line in GOAL_SETTING_PROMPT.splitlines()
            if line.strip().startswith('{"type":')]


def test_prompt_examples_are_valid_and_extract_numeric_criterion():
    first, second, third = map(parse_goal_setting_response, examples())
    assert isinstance(first, GoalQuestionResponse)
    assert first.field == "deadline"
    assert "850" in first.state.candidates[0].completion_criteria
    assert isinstance(second, GoalDraftResponse)
    assert second.drafts[0].deadline_status == "undecided"
    assert isinstance(third, GoalDraftResponse)
    assert {c.field for c in third.corrections} == {"title", "completion_criteria"}


def test_score_correction_example_passes_state_transition():
    _, initial, correction = examples()
    previous = parse_goal_setting_response(initial).to_state()
    llm = Mock()
    llm.generate.return_value = correction
    response, context = GoalSettingService(llm).run_turn(
        "목표 점수를 900점으로 바꿔줘", GoalConversationContext(state=previous),
        reference_date=DATE,
    )
    assert isinstance(response, GoalDraftResponse)
    candidate = context.state.candidates[0]
    assert candidate.candidate_id == "candidate-1"
    assert "900" in candidate.title and "900" in candidate.completion_criteria
    assert candidate.deadline_status == "undecided"
    llm.generate.assert_called_once()


def test_missing_correction_is_rejected_and_logged(caplog):
    _, initial, correction = examples()
    previous = parse_goal_setting_response(initial).to_state()
    payload = json.loads(correction)
    payload["corrections"] = payload["corrections"][:1]
    llm = Mock()
    llm.generate.return_value = json.dumps(payload, ensure_ascii=False)
    with caplog.at_level(logging.DEBUG, logger="app.agents.goal_setting"):
        response, context = GoalSettingService(llm).run_turn(
            "목표 점수를 900점으로 바꿔줘", GoalConversationContext(state=previous),
            reference_date=DATE,
        )
    assert isinstance(response, ErrorResponse)
    assert response.code == "INVALID_LLM_RESPONSE"
    assert context.state == previous
    assert "InvalidGoalStateTransition" in caplog.text
    assert "정정 근거가 일치하지 않습니다" in caplog.text
    assert "900점" not in caplog.text
    assert llm.generate.call_count == 2


def test_bad_json_diagnostic_does_not_include_raw_input(caplog):
    llm = Mock()
    llm.generate.return_value = "invalid PRIVATE_TEST_TEXT"
    with caplog.at_level(logging.DEBUG, logger="app.agents.goal_setting"):
        result = GoalSettingService(llm).run("토익", GoalSettingState(), reference_date=DATE)
    assert isinstance(result, ErrorResponse)
    assert "json_invalid" in caplog.text
    assert "PRIVATE_TEST_TEXT" not in caplog.text


def test_router_logs_only_validated_route(caplog):
    llm = Mock()
    llm.generate.return_value = '{"route":"goal"}'
    with caplog.at_level(logging.DEBUG, logger="app.agents.goal_router"):
        result = GoalRouter(llm).classify("PRIVATE_TEST_TEXT", GoalConversationContext())
    assert result == "goal"
    assert "goal_route=goal" in caplog.text
    assert "PRIVATE_TEST_TEXT" not in caplog.text
