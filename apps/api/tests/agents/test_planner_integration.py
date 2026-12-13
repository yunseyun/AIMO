
"""Coach와 Planner의 대화 흐름 통합 테스트."""

import json

from datetime import date
from unittest.mock import Mock

import pytest

from app.agents.goal_router import GoalRouter

from app.agents.goal_schemas import (
    GoalCandidate,
    GoalDraftResponse,
    GoalSettingState,
    GoalCorrection,
)

from app.agents.goal_setting import GoalSettingService

from app.agents.goal_state import GoalConversationContext

from app.agents.orchestrator import AgentOrchestrator

from app.agents.planner import PlannerService

from app.agents.planner_schemas import (
    WeeklyPlanningContext,
)

from app.agents.planner_state import (
    PlannerTurnInput,
)

from app.agents.llm_client import LLMError

from app.agents.schemas import (
    ErrorResponse,
    MessageResponse,
)

from app.agents.tools import create_mock_registry


DATE = date(2026, 11, 25)


# ==================================================
# 1. 공통 테스트 데이터
# ==================================================

def make_state(**changes):

    data = {
        "candidate_id": "candidate-1",
        "title": "AI 프로젝트 완성",
        "completion_criteria": "시연 가능한 데모 완성",
        "deadline_status": "undecided",
        "priority": "높음",
    }

    data.update(changes)

    return GoalSettingState(
        candidates=[
            GoalCandidate(**data)
        ]
    )


def make_goal_context():

    return GoalConversationContext(
        state=make_state(),
        draft_presented=True,
    )


def make_planning_input():

    return PlannerTurnInput(
        semester_start=date(2026, 9, 1),

        semester_end=date(2026, 12, 31),

        weekly_context=[
            WeeklyPlanningContext(
                week_start=date(2026, 11, 23),
                available_minutes=480,
                availability_confirmed=True,
                remaining_minutes=120,
            ),

            WeeklyPlanningContext(
                week_start=date(2026, 11, 30),
                available_minutes=360,
                availability_confirmed=True,
                remaining_minutes=0,
            ),
        ],
    )


def planner_json():

    return json.dumps(
        {
            "type": "planner_draft",

            "plans": [
                {
                    "candidate_id": "candidate-1",

                    "milestones": [
                        {
                            "title": "개발 범위 확정",
                            "month_index": 1,
                            "completion_criteria": "기능 명세 작성",
                        },

                        {
                            "title": "데모 구현",
                            "month_index": 2,
                            "completion_criteria": "시연 성공",
                        },
                    ],

                    "tasks": [
                        {
                            "title": "주제 후보 조사",
                            "est_minutes": 60,
                            "done_criteria": "후보 3개 정리",
                            "milestone_index": 0,
                            "week_start": "2026-11-23",
                        }
                    ],
                }
            ],

            "confirmation_items": [],
            "notes": [],
        },
        ensure_ascii=False,
    )


# ==================================================
# 2. Main Agent 테스트 환경
# ==================================================

@pytest.fixture
def setup():

    main_llm = Mock()

    router_llm = Mock()

    goal_llm = Mock()

    planner_llm = Mock()

    planner_llm.generate.return_value = planner_json()

    agent = AgentOrchestrator(
        main_llm,
        create_mock_registry(),

        goal_router=GoalRouter(router_llm),

        goal_service=GoalSettingService(goal_llm),

        planner_service=PlannerService(planner_llm),
    )

    # 일반 Agent의 실제 Tool 실행은 차단한다.
    # Planner 전용 시간 검증 Mock Tool은 정상 실행한다.
    agent.executor.execute = Mock(
        side_effect=AssertionError(
            "일반 Agent 도구가 실행되면 안 됩니다."
        )
    )

    return agent, main_llm, router_llm, goal_llm, planner_llm


def turn(
    agent,
    message,
    context,
    **changes,
):

    arguments = {
        "user_id": "test-user",
        "context": context,
        "reference_date": DATE,
        "planning_input": make_planning_input(),
    }

    arguments.update(changes)

    return agent.run_turn(
        message,
        **arguments,
    )


def create_pending_plan(setup):

    agent, _, router, _, _ = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    response, context = turn(
        agent,
        "이 목표로 계획 만들어줘",
        make_goal_context(),
    )

    assert isinstance(response, MessageResponse)

    assert context.pending_plan is not None

    return response, context


# ==================================================
# 3. Coach에서 Planner로 전달
# ==================================================

def test_coach_to_planner(setup):

    agent, main, router, goal, planner = setup

    router.generate.side_effect = [
        '{"route":"goal"}',
        '{"route":"planner"}',
    ]

    goal.generate.return_value = (
        GoalDraftResponse.from_state(
            make_state(),
            content="목표 초안입니다.",
        ).model_dump_json()
    )

    response, context = turn(
        agent,
        "AI 프로젝트를 완성하고 싶어. "
        "시연 가능한 데모가 목표이고 기한은 미정이야. "
        "우선순위는 높아.",
        GoalConversationContext(),
    )

    assert context.draft_presented is True

    response, context = turn(
        agent,
        "좋아. 이 목표로 계획 만들어줘.",
        context,
    )

    assert isinstance(response, MessageResponse)

    assert "로드맵 초안" in response.content

    assert "주제 후보 조사" in response.content

    assert context.pending_plan is not None

    assert context.draft_presented is False

    result = context.pending_plan.result

    assert result.stored is False

    assert (
        result.final.weekly_results[0].remaining_minutes
        == 180
    )

    payload = json.loads(
        planner.generate.call_args.args[0][1]["content"]
    )

    assert payload["goals"][0]["title"] == (
        "AI 프로젝트 완성"
    )

    assert payload["goals"][0]["priority"] == "높음"

    assert payload["goals"][0]["deadline"] is None

    assert context.pending_plan.to_payload()[
        "ready_for_plan_confirmation"
    ] is True

    # 대화 상태 JSON 변환 후 복원 가능 여부
    restored = (
        GoalConversationContext.model_validate_json(
            context.model_dump_json()
        )
    )

    assert restored == context

    main.select.assert_not_called()

    agent.executor.execute.assert_not_called()


# ==================================================
# 4. 목표 정보 부족
# ==================================================

@pytest.mark.parametrize(
    "context",
    [
        GoalConversationContext(),

        GoalConversationContext(
            state=make_state(
                completion_criteria=None,
            )
        ),
    ],
)
def test_incomplete_goal(setup, context):

    agent, _, router, _, planner = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    response, updated = turn(
        agent,
        "계획 만들어줘",
        context,
    )

    assert "먼저 확인" in response.content

    assert updated == context

    planner.generate.assert_not_called()


# ==================================================
# 5. 계획 맥락 누락 및 잘못된 입력
# ==================================================

def test_missing_planning_input(setup):

    agent, _, router, _, planner = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    context = make_goal_context()

    response, updated = turn(
        agent,
        "계획 만들어줘",
        context,
        planning_input=None,
    )

    assert "학기 기간" in response.content

    assert updated == context

    planner.generate.assert_not_called()


def test_invalid_planning_input(setup):

    agent, _, router, _, planner = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    invalid_input = make_planning_input()

    invalid_input.weekly_context.clear()

    response, _ = turn(
        agent,
        "계획 만들어줘",
        make_goal_context(),
        planning_input=invalid_input,
    )

    assert isinstance(response, ErrorResponse)

    assert response.code == "INVALID_USER_CONTEXT"

    planner.generate.assert_not_called()


# ==================================================
# 6. 계획 초안 확인 및 거절
# ==================================================

@pytest.mark.parametrize(
    "route, keep_plan",
    [
        ("planner_approval", True),
        ("planner_reject", False),
    ],
)
def test_plan_review(
    setup,
    route,
    keep_plan,
):

    agent, main, router, goal, planner = setup

    _, context = create_pending_plan(setup)

    router.generate.return_value = json.dumps(
        {"route": route}
    )

    message = (
        "이 계획으로 진행할래"
        if keep_plan
        else "이 계획은 취소해줘"
    )

    response, updated = turn(
        agent,
        message,
        context,
    )

    assert isinstance(response, MessageResponse)

    assert updated.state == context.state

    assert (
        updated.pending_plan is not None
    ) == keep_plan

    if keep_plan:

        assert updated.pending_plan.result.stored is False

        assert "연결되지 않았어요" in response.content

    else:

        assert "초안을 제외했어요" in response.content

    planner.generate.assert_called_once()

    goal.generate.assert_not_called()

    main.select.assert_not_called()

    agent.executor.execute.assert_not_called()


# ==================================================
# 7. 일반 대화 및 목표 변경
# ==================================================

def test_general_turn_clears_plan(setup):

    agent, main, router, _, planner = setup

    _, context = create_pending_plan(setup)

    router.generate.return_value = (
        '{"route":"general"}'
    )

    main.select.return_value = MessageResponse(
        content="안녕하세요."
    )

    response, updated = turn(
        agent,
        "안녕",
        context,
    )

    assert response.content == "안녕하세요."

    assert updated.pending_plan is None

    assert updated.state == context.state

    planner.generate.assert_called_once()


def test_goal_revision_clears_plan(setup):

    agent, _, router, goal, planner = setup

    _, context = create_pending_plan(setup)

    router.generate.return_value = (
        '{"route":"goal"}'
    )

    corrected = GoalDraftResponse.from_state(
        make_state(
            deadline_status="specified",
            deadline=date(2026, 12, 31),
        ),
        content="수정된 목표 초안",
    )

    corrected.corrections = [
        GoalCorrection(
            candidate_id="candidate-1",
            field="deadline",
            evidence="12월 31일",
        )
    ]

    goal.generate.return_value = (
        corrected.model_dump_json()
    )

    response, updated = turn(
        agent,
        "목표 기한을 12월 31일로 바꿔줘",
        context,
    )

    assert isinstance(response, MessageResponse)

    assert updated.pending_plan is None

    assert updated.draft_presented is True

    assert updated.state.candidates[0].deadline == (
        date(2026, 12, 31)
    )

    planner.generate.assert_called_once()


# ==================================================
# 8. Planner 실행 오류 및 확인 질문
# ==================================================

def test_planner_error_preserves_context(setup):

    agent, _, router, _, planner = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    planner.generate.side_effect = LLMError(
        "private API error"
    )

    context = make_goal_context()

    response, updated = turn(
        agent,
        "계획 만들어줘",
        context,
    )

    assert isinstance(response, ErrorResponse)

    assert response.code == "LLM_REQUEST_ERROR"

    assert updated == context


def test_planner_clarification(setup):

    agent, _, router, _, planner = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    planner.generate.return_value = json.dumps({
        "type": "planner_clarification",
        "content": "추가 정보가 필요합니다.",
    })

    response, updated = turn(
        agent,
        "계획 만들어줘",
        make_goal_context(),
    )

    assert isinstance(response, MessageResponse)

    assert "추가 확인" in response.content

    assert updated.pending_plan is None


# ==================================================
# 9. 기존 B2-03 호환성
# ==================================================

def test_planner_disabled(setup):

    agent, _, router, _, planner = setup

    agent.planner_service = None

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    response, _ = turn(
        agent,
        "계획 만들어줘",
        make_goal_context(),
    )

    assert isinstance(response, ErrorResponse)

    assert response.code == "INVALID_LLM_RESPONSE"

    planner.generate.assert_not_called()


# ==================================================
# 10. 이전 검증 정보 사용 방지
# ==================================================

def test_changed_capacity_invalidates_plan(setup):

    agent, _, router, _, planner = setup

    _, context = create_pending_plan(setup)

    changed_input = make_planning_input()

    changed_input.weekly_context[0].available_minutes = 240

    router.generate.return_value = (
        '{"route":"planner_approval"}'
    )

    response, updated = turn(
        agent,
        "이 계획으로 할래",
        context,
        planning_input=changed_input,
    )

    assert "정보가 변경" in response.content

    assert updated.pending_plan is None

    planner.generate.assert_called_once()


def test_conversation_context_isolation(setup):

    agent, _, router, _, planner = setup

    _, first_context = create_pending_plan(setup)

    router.generate.return_value = (
        '{"route":"planner_approval"}'
    )

    response, second_context = turn(
        agent,
        "이 계획으로 할래",
        GoalConversationContext(),
        user_id="another-user",
    )

    assert "먼저 검토할" in response.content

    assert second_context.pending_plan is None

    assert first_context.pending_plan is not None

    planner.generate.assert_called_once()


# ==================================================
# 11. 검증 이전 LLM 설명의 직접 출력 방지
# ==================================================

def test_unverified_notes_not_rendered(setup):

    _, _, _, _, planner = setup

    payload = json.loads(planner_json())

    misleading_note = (
        "이 초안은 아직 서버의 시간 검증을 "
        "거치지 않은 상태예요."
    )

    payload["notes"] = [
        misleading_note,
    ]

    planner.generate.return_value = json.dumps(
        payload,
        ensure_ascii=False,
    )

    response, context = create_pending_plan(setup)

    # 검증 이전 설명을 사용자에게 직접 출력하지 않는다.
    assert misleading_note not in response.content

    # 실제 서버의 시간 검증 결과는 출력한다.
    assert (
        "시간 총량 검증을 통과한 초안"
        in response.content
    )

    # 내부 데이터에서는 원본 설명을 보존한다.
    assert (
        context.pending_plan.result.final.draft.notes
        == [misleading_note]
    )

    # 실제 저장되지 않았다는 상태를 유지한다.
    assert context.pending_plan.result.stored is False


# ==================================================
# 12. 기존 가용 시간 활용 요청의 Router 오분류 방지
# ==================================================

@pytest.mark.parametrize(
    "message, goal_count, planner_enabled, expected",
    [
        (
            "현재 가용 시간에 맞춰 월별 로드맵과 "
            "주간 계획을 만들어줘.",
            1,
            True,
            "planner",
        ),
        (
            "부족한 가용 시간을 고려해서 "
            "두 목표의 계획을 만들어줘.",
            2,
            True,
            "planner",
        ),
        (
            "지금 가능한 시간 안에서 "
            "모든 목표의 계획을 만들어줘.",
            2,
            True,
            "planner",
        ),
        (
            "이번 주 가용 시간을 2시간으로 "
            "변경하고 계획을 만들어줘.",
            1,
            True,
            "clarify",
        ),
        (
            "현재 가용 시간에 맞춰 계획을 만들어줘. "
            "목표 기한도 바꿔줘.",
            1,
            True,
            "clarify",
        ),
        (
            "부족한 가용 시간을 고려해서 "
            "두 목표의 계획을 만들어줘.",
            1,
            True,
            "clarify",
        ),
        (
            "현재 가용 시간에 맞춰 "
            "주간 계획을 만들어줘.",
            1,
            False,
            "clarify",
        ),
    ],
)
def test_existing_capacity_route_correction(
    message,
    goal_count,
    planner_enabled,
    expected,
):

    llm = Mock()

    # LLM이 clarify를 반환하는 상황을 강제로 재현한다.
    llm.generate.return_value = '{"route":"clarify"}'

    router = GoalRouter(llm)

    context = make_goal_context()

    if goal_count == 2:

        context.state.candidates.append(
            GoalCandidate(
                candidate_id="candidate-2",
                title="토익 850점 달성",
                completion_criteria="공식 시험 850점",
                deadline_status="undecided",
                priority="보통",
            )
        )

    route = router.classify(
        message,
        context,
        planner_enabled=planner_enabled,
    )

    assert route == expected

    # 추가 LLM 호출 없이 보완한다.
    llm.generate.assert_called_once()


def test_capacity_route_correction_requires_complete_goal():

    llm = Mock()

    llm.generate.return_value = '{"route":"clarify"}'

    router = GoalRouter(llm)

    context = GoalConversationContext(
        state=make_state(
            completion_criteria=None,
        )
    )

    route = router.classify(
        "현재 가용 시간에 맞춰 주간 계획을 만들어줘.",
        context,
        planner_enabled=True,
    )

    assert route == "clarify"


@pytest.mark.parametrize(
    "original_route",
    [
        "goal",
        "general",
        "planner",
    ],
)
def test_capacity_route_correction_preserves_other_routes(
    original_route,
):

    llm = Mock()

    llm.generate.return_value = json.dumps({
        "route": original_route,
    })

    router = GoalRouter(llm)

    route = router.classify(
        "현재 가용 시간에 맞춰 주간 계획을 만들어줘.",
        make_goal_context(),
        planner_enabled=True,
    )

    assert route == original_route


# ==================================================
# 13. 미확정 가용 시간 표시 및 중복 확인 방지
# ==================================================

@pytest.mark.parametrize(
    "include_goal_change",
    [
        False,
        True,
    ],
)
def test_unconfirmed_availability_confirmation(
    setup,
    include_goal_change,
):

    agent, _, router, _, planner = setup

    router.generate.return_value = (
        '{"route":"planner"}'
    )

    planning_input = make_planning_input()

    # 첫 번째 주: 가용 시간 미입력
    planning_input.weekly_context[0].available_minutes = None

    planning_input.weekly_context[0].availability_confirmed = None

    # 두 번째 주: 가용 시간 미확정
    planning_input.weekly_context[1].availability_confirmed = False

    payload = json.loads(planner_json())

    availability_item = {
        "kind": "availability",
        "description": "이번 주 가용 시간을 확인해 주세요.",
    }

    payload["confirmation_items"] = [
        availability_item,
    ]

    if include_goal_change:

        payload["confirmation_items"].append({
            "kind": "goal_change",
            "description": "목표 기한 변경은 별도 확인이 필요해요.",
        })

    planner.generate.return_value = json.dumps(
        payload,
        ensure_ascii=False,
    )

    response, context = turn(
        agent,
        "이 목표로 계획 만들어줘",
        make_goal_context(),
        planning_input=planning_input,
    )

    assert isinstance(response, MessageResponse)

    assert context.pending_plan is not None

    result = context.pending_plan.result

    # 미입력과 미확정을 구분하여 출력한다.
    assert "가용 시간: 미입력" in response.content

    assert "가용 시간: 360분 (미확정)" in response.content

    assert (
        "잠정 상태: 기본 배정 한도 이내"
        in response.content
    )

    assert result.ready_for_plan_confirmation is False

    expected_requirements = [
        "plan_confirmation",
        "availability_confirmation",
    ]

    if include_goal_change:

        expected_requirements.append(
            "separate_change_confirmation"
        )

    assert (
        result.confirmation_requirements
        == expected_requirements
    )

    # 가용 시간 관련 제안은 별도 영역에서 안내한다.
    assert (
        "가용 시간 확인 시 함께 검토할 제안:"
        in response.content
    )

    # 실제 목표 변경 제안이 있는 경우에만
    # 별도 변경 확인 영역을 출력한다.
    assert (
        "별도로 확인할 변경 제안:"
        in response.content
    ) == include_goal_change

    # 원래 LLM이 생성한 확인 항목은 보존한다.
    assert (
        result.final.draft.confirmation_items[0]
        .model_dump(mode="json")
        == availability_item
    )

    assert result.stored is False


def test_confirmed_availability_change_is_preserved(
    setup,
):

    _, _, _, _, planner = setup

    payload = json.loads(planner_json())

    payload["confirmation_items"] = [
        {
            "kind": "availability",
            "description": "다음 주 가용 시간 확대를 검토해 주세요.",
        }
    ]

    planner.generate.return_value = json.dumps(
        payload,
        ensure_ascii=False,
    )

    response, context = create_pending_plan(setup)

    result = context.pending_plan.result

    # 이미 확정된 가용 시간의 변경 제안은
    # 단순한 정보 확인과 구분한다.
    assert result.confirmation_requirements == [
        "plan_confirmation",
        "separate_change_confirmation",
    ]

    assert (
        "별도로 확인할 변경 제안:"
        in response.content
    )

    assert (
        "다음 주 가용 시간 확대를 검토해 주세요."
        in response.content
    )

    # 현재 가용 시간을 임의로 변경하지 않는다.
    assert (
        result.final.weekly_results[1].available_minutes
        == 360
    )

    assert result.ready_for_plan_confirmation is True

    assert result.stored is False
