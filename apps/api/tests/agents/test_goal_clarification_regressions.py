"""S-09과 후속 정보 유실에 대한 회귀 테스트. 실제 API를 호출하지 않는다."""
import json
from datetime import date
from unittest.mock import Mock

import pytest

from app.agents.goal_router import GoalRouter
from app.agents.goal_schemas import (
    GoalCandidate, GoalClarificationResponse, GoalQuestionResponse, GoalSettingState,
)
from app.agents.goal_setting import GoalSettingService, bare_deadline_label
from app.agents.goal_state import GoalConversationContext
from app.agents.orchestrator import AgentOrchestrator
from app.agents.prompts.goal_setting import GOAL_SETTING_PROMPT
from app.agents.prompts.goal_routing import GOAL_ROUTING_PROMPT
from app.agents.prompts.system import SYSTEM_PROMPT
from app.agents.schemas import MessageResponse
from app.agents.tools import ToolRegistry

DATE = date(2026, 12, 4)
DEADLINE_MESSAGE = "12월 31일까지 완료하고 싶어."


def make_context(*, previous_field="completion_criteria", single=False, same_title=False):
    candidates = [GoalCandidate(candidate_id="candidate-1", title="AI 웹 프로젝트 완성")]
    if not single:
        candidates.append(GoalCandidate(
            candidate_id="candidate-2", title="프로젝트 개선" if same_title else "토익 850점 달성",
            completion_criteria="시험 850점 이상" if not same_title else "개선 완료",
        ))
    state = GoalSettingState(candidates=candidates)
    question = GoalQuestionResponse(content="추가 정보를 알려 주세요.", state=state,
                                    candidate_id="candidate-1", field=previous_field)
    return GoalConversationContext(state=state, previous_question=question)


def test_ambiguous_deadline_is_intercepted_and_preserved(caplog):
    initial = make_context()
    llm = Mock()
    with caplog.at_level("DEBUG", logger="app.agents.goal_setting"):
        response, context = GoalSettingService(llm).run_turn(DEADLINE_MESSAGE, initial, reference_date=DATE)
    assert isinstance(response, GoalClarificationResponse)
    assert context.state == initial.state
    assert context.previous_question == response
    assert context.clarification_history[0].user_message == DEADLINE_MESSAGE
    assert "12월 31일" in response.content
    assert "AI 웹 프로젝트 완성" in response.content and "토익 850점 달성" in response.content
    assert "ambiguous_deadline_target" in caplog.text
    assert DEADLINE_MESSAGE not in caplog.text
    llm.generate.assert_not_called()


@pytest.mark.parametrize("choice,target", [("프로젝트!", 0), ("토익", 1), ("1번", 0), ("목표 2번", 1)])
def test_confirmed_deadline_target_recovers_original_date(choice, target):
    llm = Mock()
    service = GoalSettingService(llm)
    initial = make_context()
    _, pending = service.run_turn(DEADLINE_MESSAGE, initial, reference_date=DATE)
    response, final = service.run_turn(choice, pending, reference_date=DATE)
    assert isinstance(response, GoalQuestionResponse)
    assert final.state.candidates[target].deadline == date(2026, 12, 31)
    assert final.state.candidates[target].deadline_status == "specified"
    assert final.state.candidates[1-target] == initial.state.candidates[1-target]
    assert final.state.candidates[target].candidate_id == initial.state.candidates[target].candidate_id
    assert final.state.candidates[target].title == initial.state.candidates[target].title
    assert final.state.candidates[target].completion_criteria == initial.state.candidates[target].completion_criteria
    assert final.previous_question.field in {"completion_criteria", "deadline"}
    assert not final.clarification_history
    llm.generate.assert_not_called()


@pytest.mark.parametrize("message,kwargs", [
    ("프로젝트는 12월 31일까지 완료하고 싶어.", {}),
    (DEADLINE_MESSAGE, {"previous_field": "deadline"}),
    (DEADLINE_MESSAGE, {"single": True}),
    ("12월 31일까지 완료하고 토익은 1월 10일까지", {}),
    ("2월 30일까지", {}),
])
def test_deadline_guard_does_not_intercept_other_inputs(message, kwargs):
    initial = make_context(**kwargs)
    llm = Mock()
    llm.generate.return_value = GoalClarificationResponse(content="확인", state=initial.state).model_dump_json()
    result, _ = GoalSettingService(llm).run_turn(message, initial, reference_date=DATE)
    assert isinstance(result, GoalClarificationResponse)
    llm.generate.assert_called_once()


def test_ambiguous_goal_name_keeps_history_and_uses_llm():
    initial = make_context(same_title=True)
    llm = Mock()
    service = GoalSettingService(llm)
    _, pending = service.run_turn(DEADLINE_MESSAGE, initial, reference_date=DATE)
    llm.generate.return_value = GoalClarificationResponse(content="어느 프로젝트인가요?", state=pending.state).model_dump_json()
    _, updated = service.run_turn("프로젝트", pending, reference_date=DATE)
    assert updated.state == initial.state
    assert [item.user_message for item in updated.clarification_history] == [DEADLINE_MESSAGE, "프로젝트"]
    payload = json.loads(llm.generate.call_args.args[0][1]["content"])
    assert payload["clarification_history"][0]["user_message"] == DEADLINE_MESSAGE
    llm.generate.assert_called_once()


def test_past_month_day_is_left_to_llm_for_date_interpretation():
    llm = Mock()
    service = GoalSettingService(llm)
    initial = make_context()
    _, pending = service.run_turn("1월 10일까지", initial, reference_date=DATE)
    llm.generate.return_value = GoalClarificationResponse(content="어느 해인가요?", state=pending.state).model_dump_json()
    _, updated = service.run_turn("프로젝트", pending, reference_date=DATE)
    assert updated.state == initial.state
    assert len(updated.clarification_history) == 2
    llm.generate.assert_called_once()


def test_full_agent_clarification_and_resolution():
    main = Mock(spec=["select", "summarize"])
    router_llm = Mock()
    router_llm.generate.return_value = '{"route":"goal"}'
    goal_llm = Mock()
    registry = Mock(spec=ToolRegistry)
    agent = AgentOrchestrator(main, registry, goal_router=GoalRouter(router_llm),
                              goal_service=GoalSettingService(goal_llm))
    agent.executor.execute = Mock()
    initial = make_context()
    response, pending = agent.run_turn(DEADLINE_MESSAGE, user_id="test_user", context=initial, reference_date=DATE)
    assert isinstance(response, MessageResponse)
    assert "12월 31일" in response.content
    assert response.content == pending.previous_question.content
    assert pending.clarification_history[0].user_message == DEADLINE_MESSAGE
    response, final = agent.run_turn("프로젝트!", user_id="test_user", context=pending, reference_date=DATE)
    assert isinstance(response, MessageResponse)
    assert "AI 웹 프로젝트 완성" in response.content
    assert "예를 들면" in response.content
    assert final.state.candidates[0].deadline == date(2026, 12, 31)
    assert final.state.candidates[1].deadline is None
    assert final.previous_question.field == "completion_criteria"
    assert final.clarification_history == []
    assert router_llm.generate.call_count == 2
    goal_llm.generate.assert_not_called()
    main.select.assert_not_called()
    agent.executor.execute.assert_not_called()


def test_prompt_rules_for_context_and_mvp():
    assert "Python 및 FastAPI 학습 예정" in GOAL_SETTING_PROMPT
    assert "명시적으로 보류한 경우에만" in GOAL_SETTING_PROMPT
    assert "직전 질문과 다른 필드" in GOAL_SETTING_PROMPT
    assert "이전 답변을 적용하지 못한 채" in GOAL_SETTING_PROMPT
    assert "clarification_history에 대한 짧은 목표 이름/번호" in GOAL_ROUTING_PROMPT
    assert "사용자가 요청하지 않은 요일별 배치" in SYSTEM_PROMPT


def test_date_label_only_matches_complete_date_answer():
    assert bare_deadline_label("2026년 12월 31일까지 달성하고 싶어요.") == "2026년 12월 31일"
    assert bare_deadline_label("12월 31일까지") == "12월 31일"
    assert bare_deadline_label("12월 31일까지 프로젝트") is None
    assert bare_deadline_label("2월 30일까지") is None


def test_existing_deadline_is_not_silently_overwritten_by_guard():
    original = make_context()
    data = original.state.model_dump()
    data["candidates"][0].update(deadline=date(2026, 12, 25), deadline_status="specified")
    state = GoalSettingState.model_validate(data)
    question = GoalQuestionResponse(content="완료 기준?", state=state,
                                    candidate_id="candidate-1", field="completion_criteria")
    initial = GoalConversationContext(state=state, previous_question=question)
    llm = Mock()
    service = GoalSettingService(llm)
    _, pending = service.run_turn(DEADLINE_MESSAGE, initial, reference_date=DATE)
    llm.generate.return_value = GoalClarificationResponse(content="기존 기한 변경인가요?", state=state).model_dump_json()
    _, updated = service.run_turn("프로젝트", pending, reference_date=DATE)
    assert updated.state == state
    assert updated.state.candidates[0].deadline == date(2026, 12, 25)
    assert len(updated.clarification_history) == 2
    llm.generate.assert_called_once()


def test_explicit_future_year_is_retained():
    service = GoalSettingService(Mock())
    _, pending = service.run_turn("2027년 1월 10일까지", make_context(), reference_date=DATE)
    _, updated = service.run_turn("프로젝트", pending, reference_date=DATE)
    assert updated.state.candidates[0].deadline == date(2027, 1, 10)
    assert updated.state.candidates[1].deadline is None
    service.llm.generate.assert_not_called()
