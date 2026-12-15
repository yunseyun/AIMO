"""상태 기반 채팅 실행 환경 테스트. 외부 AI 및 DB 연결 없음."""
from datetime import date
import json
from unittest.mock import Mock

import anyio
import pytest

from app.agents import chat_runtime
from app.agents.goal_schemas import (
    GoalCandidate, GoalDraftResponse, GoalQuestionResponse, GoalSettingState,
)
from app.agents.goal_state import GoalConversationContext
from app.agents.llm_client import LLMError
from app.agents.schemas import MessageResponse
from app.agents.tools import create_mock_registry
from app.config import Settings

DATE = date(2026, 12, 14)


@pytest.fixture
def registry(monkeypatch):
    result = create_mock_registry()
    monkeypatch.setattr(chat_runtime, 'create_real_registry', lambda **kw: result)
    return result


def test_legacy_builder_remains_unchanged(registry):
    agent = chat_runtime.build_chat_agent(
        db=Mock(), user_id='user-a', settings=Settings(_env_file=None, ai_mode='mock'),
    )
    assert agent.goal_service is None
    assert agent.registry is registry
    assert isinstance(agent.run('안녕', user_id='user-a'), MessageResponse)


def test_real_builder_connects_existing_components(registry, monkeypatch):
    main, goal, planner = Mock(), Mock(), Mock()
    monkeypatch.setattr(chat_runtime, 'BazeAgentLLM', lambda **kw: main)
    monkeypatch.setattr(chat_runtime, 'BazeGoalSettingLLM', lambda: goal)
    monkeypatch.setattr(chat_runtime, 'BazePlannerLLM', lambda: planner)
    agent = chat_runtime.build_goal_chat_agent(
        db=Mock(), user_id='user-a', settings=Settings(_env_file=None, ai_mode='real'),
    )
    assert agent.registry is registry
    assert agent.llm is main
    assert agent.goal_router.llm is goal
    assert agent.goal_service.llm is goal
    assert agent.planner_service.llm is planner


def test_mock_mode_requires_explicit_structured_models(registry):
    with pytest.raises(LLMError):
        chat_runtime.build_goal_chat_agent(
            db=Mock(), user_id='user-a', settings=Settings(_env_file=None, ai_mode='mock'),
        )


def test_two_turns_restore_state_across_new_agents(registry):
    initial = GoalSettingState(candidates=[GoalCandidate(
        candidate_id='candidate-1', title='토익 850점',
        completion_criteria='공식 시험 850점 이상',
    )])
    question = GoalQuestionResponse(content='언제까지?', state=initial,
                                    candidate_id='candidate-1', field='deadline')
    complete = GoalSettingState(candidates=[GoalCandidate(
        candidate_id='candidate-1', title='토익 850점',
        completion_criteria='공식 시험 850점 이상', deadline_status='undecided',
    )])
    draft = GoalDraftResponse.from_state(complete, content='목표 초안')
    goal = Mock(spec=['generate'])
    goal.generate.side_effect = [
        '{"route":"goal"}', question.model_dump_json(),
        '{"route":"goal"}', draft.model_dump_json(),
    ]
    planner = Mock(spec=['generate'])

    def build():
        return chat_runtime.build_goal_chat_agent(
            db=Mock(), user_id='user-a', settings=Settings(_env_file=None, ai_mode='mock'),
            goal_llm=goal, planner_llm=planner,
        )

    async def scenario():
        first, state = await chat_runtime.run_goal_chat_turn(
            build(), '토익 850점 받고 싶어', user_id='user-a',
            context=GoalConversationContext(), reference_date=DATE,
        )
        assert isinstance(first, MessageResponse)
        assert state.previous_question is not None
        # DB 저장/복원을 모사. 실제 DB 영속화는 이 단계의 범위가 아니다.
        restored = GoalConversationContext.model_validate_json(state.model_dump_json())
        second, final = await chat_runtime.run_goal_chat_turn(
            build(), '아직 미정이야', user_id='user-a', context=restored, reference_date=DATE,
        )
        assert isinstance(second, MessageResponse)
        assert final.draft_presented
        assert final.previous_question is None
        payload = json.loads(goal.generate.call_args.args[0][1]['content'])
        assert payload['previous_question']['field'] == 'deadline'
        planner.generate.assert_not_called()

    anyio.run(scenario)


def test_planner_receives_server_context(registry):
    from app.agents.planner_schemas import WeeklyPlanningContext
    from app.agents.planner_state import PlannerTurnInput
    from app.agents.schemas import ErrorResponse

    goal = Mock(spec=['generate'])
    goal.generate.return_value = '{"route":"planner"}'
    agent = chat_runtime.build_goal_chat_agent(
        db=Mock(), user_id='user-a', settings=Settings(_env_file=None, ai_mode='mock'),
        goal_llm=goal, planner_llm=Mock(spec=['generate']),
    )
    agent.planner_service.run_with_adjustment = Mock(return_value=ErrorResponse(
        code='LLM_REQUEST_ERROR', message='테스트 오류',
    ))
    context = GoalConversationContext(state=GoalSettingState(candidates=[GoalCandidate(
        candidate_id='candidate-1', title='토익 850점',
        completion_criteria='공식 시험 850점 이상', deadline_status='undecided',
    )]))
    planning_input = PlannerTurnInput(
        semester_start=date(2026, 9, 1), semester_end=date(2026, 12, 31),
        horizon_weeks=1, weekly_context=[WeeklyPlanningContext(
            week_start=DATE, available_minutes=480, availability_confirmed=True,
            remaining_minutes=120,
        )],
    )

    async def scenario():
        response, updated = await chat_runtime.run_goal_chat_turn(
            agent, '계획을 만들어 줘', user_id='user-a', context=context,
            reference_date=DATE, planning_input=planning_input,
        )
        assert isinstance(response, ErrorResponse)
        assert updated == context
        request = agent.planner_service.run_with_adjustment.call_args.args[0]
        assert request.weekly_context[0].available_minutes == 480
        assert request.weekly_context[0].remaining_minutes == 120
        assert agent.planner_service.run_with_adjustment.call_args.kwargs['user_id'] == 'user-a'

    anyio.run(scenario)
