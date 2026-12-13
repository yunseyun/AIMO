
"""Planner 시간 검증 및 Mock Tool 실행 테스트."""

from datetime import date
from unittest.mock import Mock

import pytest

from app.agents.goal_schemas import GoalDraft

from app.agents.planner import PlannerService

from app.agents.planner_schemas import (
    GoalPlanDraft,
    MilestoneDraft,
    PlannerClarificationResponse,
    PlannerDraftResponse,
    PlannerRequest,
    TaskDraft,
    WeeklyPlanningContext,
)

from app.agents.schemas import (
    ErrorResponse,
    ToolCall,
)

from app.agents.tools.executor import ToolExecutor

from app.agents.tools.registry import create_mock_registry

from app.agents.tools.planner_capacity import (
    CapacityCheckedDraft,
    calculate_week_capacity,
    check_draft_capacity,
    create_planner_capacity_registry,
)


WEEK_1 = date(2026, 11, 23)
WEEK_2 = date(2026, 11, 30)


# ==================================================
# 1. 공통 테스트 데이터
# ==================================================

def make_context(
    available=480,
    confirmed=True,
    remaining=180,
):

    return WeeklyPlanningContext(
        week_start=WEEK_1,
        available_minutes=available,
        availability_confirmed=confirmed,
        remaining_minutes=remaining,
    )


def make_request():

    return PlannerRequest(
        goals=[
            GoalDraft(
                candidate_id="candidate-1",
                title="프로젝트 완성",
                completion_criteria="데모 완성",
                deadline_status="undecided",
            ),
            GoalDraft(
                candidate_id="candidate-2",
                title="토익 850점",
                completion_criteria="850점 이상 달성",
                deadline_status="undecided",
            ),
        ],
        semester_start=date(2026, 9, 1),
        semester_end=date(2026, 12, 31),
        reference_date=date(2026, 11, 25),
        weekly_context=[
            make_context(),
            WeeklyPlanningContext(
                week_start=WEEK_2,
                available_minutes=360,
                availability_confirmed=True,
                remaining_minutes=60,
            ),
        ],
    )


def make_draft(
    first_minutes=150,
    second_minutes=120,
):

    plans = []

    for i, minutes in enumerate(
        [first_minutes, second_minutes],
        start=1,
    ):

        tasks = []

        if minutes > 0:

            tasks.append(
                TaskDraft(
                    title=f"목표 {i} 자료 조사",
                    est_minutes=minutes,
                    done_criteria="자료 3개 정리",
                    milestone_index=0,
                    week_start=WEEK_1,
                )
            )

        plans.append(
            GoalPlanDraft(
                candidate_id=f"candidate-{i}",
                milestones=[
                    MilestoneDraft(
                        title="첫 단계 완료",
                        month_index=1,
                        completion_criteria="자료 정리 완료",
                    )
                ],
                tasks=tasks,
            )
        )

    return PlannerDraftResponse(
        type="planner_draft",
        plans=plans,
        confirmation_items=[],
        notes=[],
    )


# ==================================================
# 2. 시간 검증 경계값 테스트
# ==================================================

@pytest.mark.parametrize(
    (
        "available",
        "existing",
        "proposed",
        "expected_status",
        "expected_usable",
        "expected_overload",
        "expected_over_available",
    ),
    [
        (480, 180, 204, "within", 384, 0, 0),
        (480, 180, 205, "using_buffer", 384, 1, 0),
        (480, 180, 300, "using_buffer", 384, 96, 0),
        (480, 180, 301, "needs_adjustment", 384, 97, 1),
        (0, 0, 0, "within", 0, 0, 0),
        (0, 60, 0, "needs_adjustment", 0, 60, 60),
        (481, 0, 384, "within", 384, 0, 0),
    ],
)
def test_capacity_boundaries(
    available,
    existing,
    proposed,
    expected_status,
    expected_usable,
    expected_overload,
    expected_over_available,
):

    result = calculate_week_capacity(
        make_context(
            available=available,
            remaining=existing,
        ),
        proposed,
    )

    assert result.remaining_minutes == existing + proposed

    assert result.load_status == expected_status

    assert result.usable_minutes == expected_usable

    assert result.overload_minutes == expected_overload

    assert (
        result.over_available_minutes
        == expected_over_available
    )

    assert result.feasible == (
        expected_over_available == 0
    )


# ==================================================
# 3. 가용 시간 확인 상태 검증
# ==================================================

def test_unknown_availability():

    result = calculate_week_capacity(
        make_context(
            available=None,
            confirmed=None,
        ),
        100,
    )

    assert result.remaining_minutes == 280

    assert result.available_minutes is None
    assert result.usable_minutes is None
    assert result.overload_minutes is None
    assert result.over_available_minutes is None
    assert result.load_status is None
    assert result.feasible is None


def test_unconfirmed_availability():

    request = make_request()

    request.weekly_context[0].availability_confirmed = False

    result = check_draft_capacity(
        request,
        make_draft(),
        user_id="test-user",
    )

    assert isinstance(result, CapacityCheckedDraft)

    assert result.weekly_results[0].feasible is True

    assert result.requires_availability_confirmation is True


# ==================================================
# 4. Planner 전용 Tool Registry 검증
# ==================================================

def test_registry_scope():

    registry = create_planner_capacity_registry(
        make_request(),
        user_id="test-user",
    )

    assert registry.contains("validate_schedule")

    assert not registry.contains("apply_plan_change")

    assert not create_mock_registry().contains(
        "validate_schedule"
    )

    schemas = registry.get_function_schemas()

    assert len(schemas) == 1

    assert schemas[0]["name"] == "validate_schedule"


@pytest.mark.parametrize(
    "arguments",
    [
        {
            "week_start": "2026-11-23",
            "proposed_minutes": -1,
        },
        {
            "week_start": "2026-11-23",
            "proposed_minutes": "60",
        },
        {
            "week_start": "2026-11-24",
            "proposed_minutes": 60,
        },
        {
            "week_start": "2026-11-23",
            "proposed_minutes": 60,
            "available_minutes": 9999,
        },
    ],
)
def test_invalid_tool_arguments(arguments):

    executor = ToolExecutor(
        create_planner_capacity_registry(
            make_request(),
            user_id="test-user",
        )
    )

    result = executor.execute(
        ToolCall(
            call_id="test-call",
            name="validate_schedule",
            arguments=arguments,
        ),
        user_id="test-user",
    )

    assert result.status == "error"

    assert result.error.code == "INVALID_ARGUMENTS"


def test_wrong_user():

    executor = ToolExecutor(
        create_planner_capacity_registry(
            make_request(),
            user_id="test-user",
        )
    )

    result = executor.execute(
        ToolCall(
            call_id="test-call",
            name="validate_schedule",
            arguments={
                "week_start": "2026-11-23",
                "proposed_minutes": 60,
            },
        ),
        user_id="another-user",
    )

    assert result.status == "error"
    assert result.data is None


def test_unknown_week():

    executor = ToolExecutor(
        create_planner_capacity_registry(
            make_request(),
            user_id="test-user",
        )
    )

    result = executor.execute(
        ToolCall(
            call_id="test-call",
            name="validate_schedule",
            arguments={
                "week_start": "2026-12-07",
                "proposed_minutes": 60,
            },
        ),
        user_id="test-user",
    )

    assert result.status == "error"
    assert result.data is None


# ==================================================
# 5. 전체 로드맵 검증
# ==================================================

def test_multiple_goals_share_capacity():

    result = check_draft_capacity(
        make_request(),
        make_draft(),
        user_id="test-user",
    )

    assert isinstance(result, CapacityCheckedDraft)

    first, second = result.weekly_results

    assert first.proposed_minutes == 270
    assert first.existing_remaining_minutes == 180
    assert first.remaining_minutes == 450

    assert first.load_status == "using_buffer"

    assert second.proposed_minutes == 0
    assert second.remaining_minutes == 60

    assert result.uses_buffer is True

    assert result.requires_adjustment is False


def test_existing_overload_without_new_tasks():

    request = make_request()

    request.weekly_context[0].remaining_minutes = 600

    result = check_draft_capacity(
        request,
        make_draft(
            first_minutes=0,
            second_minutes=0,
        ),
        user_id="test-user",
    )

    assert isinstance(result, CapacityCheckedDraft)

    assert result.requires_adjustment is True

    assert (
        result.weekly_results[0].over_available_minutes
        == 120
    )


def test_invalid_draft():

    draft = make_draft()

    draft.plans[0].tasks[0].week_start = date(
        2026, 12, 7
    )

    result = check_draft_capacity(
        make_request(),
        draft,
        user_id="test-user",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "INVALID_LLM_RESPONSE"


# ==================================================
# 6. PlannerService 연결 테스트
# ==================================================

def test_run_with_capacity():

    llm = Mock()

    llm.generate.return_value = (
        make_draft(
            first_minutes=200,
            second_minutes=180,
        ).model_dump_json()
    )

    result = PlannerService(llm).run_with_capacity(
        make_request(),
        user_id="test-user",
    )

    assert isinstance(result, CapacityCheckedDraft)

    assert result.requires_adjustment is True

    assert result.weekly_results[0].remaining_minutes == 560

    assert (
        result.weekly_results[0].over_available_minutes
        == 80
    )

    llm.generate.assert_called_once()


def test_clarification_skips_capacity(monkeypatch):

    import app.agents.planner as planner_module

    capacity_check = Mock()

    monkeypatch.setattr(
        planner_module,
        "check_draft_capacity",
        capacity_check,
    )

    llm = Mock()

    llm.generate.return_value = (
        PlannerClarificationResponse(
            type="planner_clarification",
            content="계획에 필요한 정보를 알려주세요.",
        ).model_dump_json()
    )

    result = PlannerService(llm).run_with_capacity(
        make_request(),
        user_id="test-user",
    )

    assert isinstance(
        result,
        PlannerClarificationResponse,
    )

    capacity_check.assert_not_called()


def test_invalid_user_skips_llm():

    llm = Mock()

    result = PlannerService(llm).run_with_capacity(
        make_request(),
        user_id="",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "INVALID_USER_CONTEXT"

    llm.generate.assert_not_called()
