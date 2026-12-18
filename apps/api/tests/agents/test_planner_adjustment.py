
"""Planner 신규 작업 조정 및 사용자 확인 테스트."""

import json

from datetime import date
from unittest.mock import Mock

import pytest

from app.agents.goal_schemas import GoalDraft

from app.agents.llm_client import LLMError

from app.agents.planner import PlannerService

from app.agents.planner_adjustment import (
    PlannerAdjustmentResult,
)

from app.agents.planner_schemas import (
    ConfirmationItem,
    GoalPlanDraft,
    MilestoneDraft,
    PlannerDraftResponse,
    PlannerClarificationResponse,
    PlannerRequest,
    TaskDraft,
    WeeklyPlanningContext,
)

from app.agents.schemas import ErrorResponse


WEEK_1 = date(2026, 11, 23)
WEEK_2 = date(2026, 11, 30)


# ==================================================
# 1. 공통 테스트 데이터
# ==================================================

def make_request(
    available=480,
    remaining=180,
    second_available=360,
    second_confirmed=True,
):

    return PlannerRequest(
        goals=[
            GoalDraft(
                candidate_id="candidate-1",
                title="프로젝트 완성",
                completion_criteria="데모 완성",
                deadline_status="undecided",
                priority="높음",
            )
        ],

        semester_start=date(2026, 9, 1),

        semester_end=date(2026, 12, 31),

        reference_date=date(2026, 11, 25),

        weekly_context=[
            WeeklyPlanningContext(
                week_start=WEEK_1,
                available_minutes=available,
                availability_confirmed=True,
                remaining_minutes=remaining,
            ),

            WeeklyPlanningContext(
                week_start=WEEK_2,
                available_minutes=second_available,
                availability_confirmed=second_confirmed,
                remaining_minutes=0,
            ),
        ],
    )


def make_task(minutes, week=WEEK_1):

    return TaskDraft(
        title="프로젝트 자료 조사",
        est_minutes=minutes,
        done_criteria="필요 자료 정리",
        milestone_index=0,
        week_start=week,
    )


def make_draft(minutes=380, confirmation_items=None):

    tasks = (
        [make_task(minutes)]
        if minutes > 0
        else []
    )

    return PlannerDraftResponse(
        type="planner_draft",

        plans=[
            GoalPlanDraft(
                candidate_id="candidate-1",

                milestones=[
                    MilestoneDraft(
                        title="기획 확정",
                        month_index=1,
                        completion_criteria="명세 작성",
                    )
                ],

                tasks=tasks,
            )
        ],

        confirmation_items=confirmation_items or [],

        notes=[],
    )


def adjustment_json(
    minutes=200,
    week=WEEK_1,
    candidate_id="candidate-1",
):

    tasks = (
        [
            make_task(
                minutes,
                week,
            ).model_dump(mode="json")
        ]
        if minutes > 0
        else []
    )

    return json.dumps(
        {
            "type": "task_adjustment",

            "plans": [
                {
                    "candidate_id": candidate_id,
                    "tasks": tasks,
                }
            ],
        },
        ensure_ascii=False,
    )


def run_planner(request, responses):

    llm = Mock()

    llm.generate.side_effect = responses

    result = PlannerService(llm).run_with_adjustment(
        request,
        user_id="test-user",
    )

    return result, llm


# ==================================================
# 2. 조정이 필요하지 않은 경우
# ==================================================

@pytest.mark.parametrize(
    "minutes, uses_buffer",
    [
        (100, False),
        (250, True),
    ],
)
def test_no_adjustment(minutes, uses_buffer):

    result, llm = run_planner(
        make_request(),
        [
            make_draft(minutes).model_dump_json(),
        ],
    )

    assert isinstance(
        result,
        PlannerAdjustmentResult,
    )

    assert result.adjustment_status == "not_needed"

    assert result.adjustment_attempts == 0

    assert result.initial == result.final

    assert result.requires_buffer_notice == uses_buffer

    assert result.ready_for_plan_confirmation is True

    assert result.stored is False

    llm.generate.assert_called_once()


# ==================================================
# 3. 시간 초과 조정 성공
# ==================================================

def test_adjustment_success():

    result, llm = run_planner(
        make_request(),
        [
            make_draft(380).model_dump_json(),

            adjustment_json(200),
        ],
    )

    assert isinstance(
        result,
        PlannerAdjustmentResult,
    )

    assert result.adjustment_status == "adjusted"

    assert result.adjustment_attempts == 1

    assert result.initial.requires_adjustment is True

    assert result.final.requires_adjustment is False

    assert (
        result.initial.weekly_results[0].remaining_minutes
        == 560
    )

    assert (
        result.final.weekly_results[0].remaining_minutes
        == 380
    )

    assert result.ready_for_plan_confirmation is True

    assert result.plan_status == "pending"

    assert result.stored is False

    assert llm.generate.call_count == 2

    payload = json.loads(
        llm.generate.call_args_list[1].args[0][1]["content"]
    )

    assert (
        payload["weekly_limits"][0]["max_new_minutes"]
        == 300
    )

    assert (
        payload["weekly_limits"][0]["preferred_new_minutes"]
        == 204
    )


# ==================================================
# 4. 기존 마일스톤 및 확인 사항 보존
# ==================================================

def test_preserve_milestones_and_confirmation():

    item = ConfirmationItem(
        kind="goal_change",
        description="목표 마감일 변경은 별도 확인 필요",
    )

    draft = make_draft(
        380,
        confirmation_items=[item],
    )

    result, _ = run_planner(
        make_request(),
        [
            draft.model_dump_json(),

            adjustment_json(200),
        ],
    )

    assert (
        result.final.draft.plans[0].milestones
        == draft.plans[0].milestones
    )

    assert (
        result.final.draft.confirmation_items
        == [item]
    )

    assert (
        "separate_change_confirmation"
        in result.confirmation_requirements
    )


# ==================================================
# 5. 가용 시간 확인 필요 상태
# ==================================================

@pytest.mark.parametrize(
    "available, confirmed",
    [
        (None, None),
        (360, False),
    ],
)
def test_availability_confirmation(
    available,
    confirmed,
):

    result, llm = run_planner(
        make_request(
            second_available=available,
            second_confirmed=confirmed,
        ),

        [
            make_draft(100).model_dump_json(),
        ],
    )

    assert result.adjustment_status == "not_needed"

    assert result.ready_for_plan_confirmation is False

    assert (
        "availability_confirmation"
        in result.confirmation_requirements
    )

    assert result.stored is False

    llm.generate.assert_called_once()


# ==================================================
# 6. 기존 작업만으로 시간이 초과되는 경우
# ==================================================

def test_existing_overload_without_new_tasks():

    result, llm = run_planner(
        make_request(
            available=300,
            remaining=345,
        ),

        [
            make_draft(0).model_dump_json(),
        ],
    )

    assert result.adjustment_status == "unresolved"

    assert result.issue == (
        "existing_load_exceeds_availability"
    )

    assert result.adjustment_attempts == 0

    assert result.ready_for_plan_confirmation is False

    llm.generate.assert_called_once()


def test_existing_overload_after_adjustment():

    result, llm = run_planner(
        make_request(
            available=300,
            remaining=345,
        ),

        [
            make_draft(150).model_dump_json(),

            adjustment_json(0),
        ],
    )

    assert result.adjustment_status == "unresolved"

    assert result.issue == (
        "existing_load_exceeds_availability"
    )

    assert (
        result.final.weekly_results[0].remaining_minutes
        == 345
    )

    assert (
        result.final.weekly_results[0].over_available_minutes
        == 45
    )

    assert result.final.draft.plans[0].tasks == []

    assert result.ready_for_plan_confirmation is False

    assert llm.generate.call_count == 2


# ==================================================
# 7. 잘못된 조정안 재시도
# ==================================================

@pytest.mark.parametrize(
    "invalid_adjustment",
    [
        "invalid-json",

        adjustment_json(
            candidate_id="wrong-id"
        ),

        adjustment_json(
            minutes=350
        ),

        adjustment_json(
            week=date(2026, 12, 7)
        ),
    ],
)
def test_adjustment_retry(invalid_adjustment):

    result, llm = run_planner(
        make_request(),

        [
            make_draft(380).model_dump_json(),

            invalid_adjustment,

            adjustment_json(200),
        ],
    )

    assert result.adjustment_status == "adjusted"

    assert result.adjustment_attempts == 2

    assert llm.generate.call_count == 3


# ==================================================
# 8. 미확인 주차로 작업을 이동하는 경우
# ==================================================

def test_cannot_increase_unknown_week():

    result, llm = run_planner(
        make_request(
            second_available=None,
            second_confirmed=None,
        ),

        [
            make_draft(380).model_dump_json(),

            adjustment_json(
                minutes=200,
                week=WEEK_2,
            ),

            adjustment_json(200),
        ],
    )

    assert result.adjustment_status == "adjusted"

    assert result.adjustment_attempts == 2

    assert (
        result.final.weekly_results[1].proposed_minutes
        == 0
    )

    assert result.ready_for_plan_confirmation is False

    assert llm.generate.call_count == 3


# ==================================================
# 9. 조정 실패 및 API 오류
# ==================================================

def test_adjustment_retry_exhausted():

    result, llm = run_planner(
        make_request(),

        [
            make_draft(380).model_dump_json(),

            "invalid",

            "invalid",
        ],
    )

    assert result.adjustment_status == "unresolved"

    assert result.issue == "adjustment_failed"

    assert result.initial == result.final

    assert result.ready_for_plan_confirmation is False

    assert llm.generate.call_count == 3


def test_adjustment_api_error():

    result, llm = run_planner(
        make_request(),

        [
            make_draft(380).model_dump_json(),

            LLMError("API error"),
        ],
    )

    assert result.adjustment_status == "unresolved"

    assert result.issue == "adjustment_api_error"

    assert result.initial == result.final

    assert result.stored is False

    assert llm.generate.call_count == 2


# ==================================================
# 10. 확인 질문 및 최초 계획 생성 오류
# ==================================================

def test_clarification_passthrough():

    clarification = PlannerClarificationResponse(
        type="planner_clarification",
        content="계획 범위를 확인해 주세요.",
    )

    result, llm = run_planner(
        make_request(),

        [
            clarification.model_dump_json(),
        ],
    )

    assert isinstance(
        result,
        PlannerClarificationResponse,
    )

    llm.generate.assert_called_once()


def test_initial_api_error_passthrough():

    result, llm = run_planner(
        make_request(),

        [
            LLMError("API error"),
        ],
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "LLM_REQUEST_ERROR"

    llm.generate.assert_called_once()


# ==================================================
# 11. 최초 계획 생성 시 주차별 신규 작업 한도 전달
# ==================================================

def test_initial_planner_receives_weekly_limits():

    request = make_request(
        available=120,
        remaining=90,
        second_available=120,
    )

    request.weekly_context[1].remaining_minutes = 60

    result, llm = run_planner(
        request,
        [
            make_draft(20).model_dump_json(),
        ],
    )

    payload = json.loads(
        llm.generate.call_args_list[0].args[0][1]["content"]
    )

    first_week = payload["weekly_limits"][0]

    second_week = payload["weekly_limits"][1]

    assert first_week["preferred_new_minutes"] == 6

    assert first_week["max_new_minutes"] == 30

    assert second_week["preferred_new_minutes"] == 36

    assert second_week["max_new_minutes"] == 60

    assert result.final.requires_adjustment is False


# ==================================================
# 12. 조정 재시도 시 구체적인 초과 정보 전달
# ==================================================

def test_adjustment_retry_receives_capacity_feedback():

    result, llm = run_planner(
        make_request(),

        [
            # 최초 계획: 380 + 기존 180 = 560분
            make_draft(380).model_dump_json(),

            # 첫 번째 조정: 허용량 300분 초과
            adjustment_json(350),

            # 두 번째 조정: 정상
            adjustment_json(200),
        ],
    )

    assert result.adjustment_status == "adjusted"

    assert result.adjustment_attempts == 2

    payload = json.loads(
        llm.generate.call_args_list[2].args[0][1]["content"]
    )

    feedback = payload[
        "previous_attempt_capacity_violations"
    ]

    assert len(feedback) == 1

    assert feedback[0]["week_start"] == "2026-11-23"

    assert feedback[0]["previous_proposed_minutes"] == 350

    assert feedback[0]["max_new_minutes"] == 300

    assert feedback[0]["excess_minutes"] == 50

    assert result.final.requires_adjustment is False


# ==================================================
# 13. Python Fallback 테스트
# ==================================================

def test_fallback_after_adjustment_failure():

    request = make_request(
        available=120,
        remaining=90,
        second_available=120,
    )

    draft = make_draft(0)

    draft.plans[0].tasks = [
        make_task(25),
        make_task(25),
        make_task(30, WEEK_2),
    ]

    result, llm = run_planner(
        request,
        [
            draft.model_dump_json(),

            # 첫 번째 조정 실패
            adjustment_json(50),

            # 두 번째 조정 실패
            adjustment_json(40),
        ],
    )

    assert result.adjustment_status == "adjusted"

    assert result.adjustment_attempts == 2

    assert result.fallback_used is True

    assert result.final.requires_adjustment is False

    assert result.final.weekly_results[0].proposed_minutes == 25

    assert result.ready_for_plan_confirmation is True

    assert result.stored is False

    # 추가 LLM 호출 없이 Python에서 조정한다.
    assert llm.generate.call_count == 3


def test_fallback_respects_multiple_goal_priorities():

    request = make_request(
        available=120,
        remaining=90,
        second_available=120,
    )

    request.weekly_context[1].remaining_minutes = 60

    request.goals.append(
        GoalDraft(
            candidate_id="candidate-2",
            title="토익 850점 달성",
            completion_criteria="공식 시험 850점",
            deadline_status="undecided",
            priority="보통",
        )
    )

    draft = make_draft(0)

    draft.plans[0].tasks = [
        make_task(25),
        make_task(25),
        make_task(30, WEEK_2),
    ]

    second_plan = GoalPlanDraft(
        candidate_id="candidate-2",

        milestones=[
            MilestoneDraft(
                title="현재 실력 진단",
                month_index=1,
                completion_criteria="약점 파악",
            )
        ],

        tasks=[
            make_task(35, WEEK_2),
            make_task(30, WEEK_2),
        ],
    )

    # 낮은 우선순위의 목표를 배열 앞에 놓더라도
    # 높은 우선순위 목표가 먼저 고려되어야 한다.
    draft.plans.insert(0, second_plan)

    result, llm = run_planner(
        request,
        [
            draft.model_dump_json(),
            "invalid",
            "invalid",
        ],
    )

    plans = {
        plan.candidate_id: plan
        for plan in result.final.draft.plans
    }

    assert result.fallback_used is True

    assert result.adjustment_status == "adjusted"

    assert len(plans) == 2

    assert plans["candidate-1"].tasks == [
        make_task(25)
    ]

    assert plans["candidate-2"].tasks == [
        make_task(35, WEEK_2)
    ]

    assert result.final.weekly_results[0].proposed_minutes == 25

    assert result.final.weekly_results[1].proposed_minutes == 35

    assert result.final.requires_adjustment is False

    assert result.stored is False

    assert llm.generate.call_count == 3


def test_fallback_preserves_task_content():

    request = make_request(
        available=120,
        remaining=90,
    )

    draft = make_draft(0)

    original_task = make_task(25)

    draft.plans[0].tasks = [
        original_task,
        make_task(40),
    ]

    result, _ = run_planner(
        request,
        [
            draft.model_dump_json(),
            "invalid",
            "invalid",
        ],
    )

    assert result.fallback_used is True

    assert result.final.draft.plans[0].tasks == [
        original_task
    ]

    assert (
        result.final.draft.plans[0].milestones
        == draft.plans[0].milestones
    )

    assert (
        result.initial.draft.plans[0].tasks
        == draft.plans[0].tasks
    )


def test_empty_adjustments_not_treated_as_success():

    result, llm = run_planner(
        make_request(),

        [
            make_draft(380).model_dump_json(),

            adjustment_json(0),

            adjustment_json(0),
        ],
    )

    assert result.adjustment_status == "unresolved"

    assert result.issue == "adjustment_failed"

    assert result.fallback_used is False

    assert result.ready_for_plan_confirmation is False

    assert result.initial == result.final

    assert result.stored is False

    assert llm.generate.call_count == 3



# ==================================================
# 14. 계획 생성 품질 개선 관련 입력 계약 테스트
# ==================================================

def test_initial_planner_receives_task_preferences():

    request = make_request()

    request.preferences = [
        "코딩 작업은 30~60분 단위로 나누고 싶어요."
    ]

    result, llm = run_planner(
        request,
        [
            make_draft(100).model_dump_json(),
        ],
    )

    messages = llm.generate.call_args.args[0]

    instructions = messages[0]["content"]

    payload = json.loads(
        messages[1]["content"]
    )

    # 사용자 선호가 최초 계획 생성에 전달되는지 확인한다.
    assert payload["preferences"] == [
        "코딩 작업은 30~60분 단위로 나누고 싶어요."
    ]

    # 작업 분해 및 여유 시간 관련 규칙을 확인한다.
    assert "30~60분" in instructions

    assert "preferred_new_minutes" in instructions

    assert "최종 완료 기준" in instructions

    assert result.adjustment_status == "not_needed"

    assert result.stored is False


def test_adjustment_receives_original_workload_and_preferences():

    request = make_request()

    request.preferences = [
        "긴 작업은 작은 단위로 나누고 싶어요."
    ]

    draft = make_draft(0)

    # 첫 번째 주 신규 작업량: 380분
    # 두 번째 주 신규 작업량: 120분
    # 전체 신규 작업량: 500분
    draft.plans[0].tasks = [
        make_task(200),
        make_task(180),
        make_task(120, WEEK_2),
    ]

    result, llm = run_planner(
        request,
        [
            draft.model_dump_json(),

            adjustment_json(200),
        ],
    )

    messages = llm.generate.call_args_list[1].args[0]

    instructions = messages[0]["content"]

    payload = json.loads(
        messages[1]["content"]
    )

    # 최초 계획의 전체 신규 작업량
    assert payload["original_total_new_minutes"] == 500

    # 최초 계획의 목표별 신규 작업량
    assert payload["original_goal_new_minutes"] == {
        "candidate-1": 500,
    }

    # 작업 조정 시에도 사용자 선호가 전달되어야 한다.
    assert payload["request"]["preferences"] == [
        "긴 작업은 작은 단위로 나누고 싶어요."
    ]

    assert "preferred_new_minutes" in instructions

    assert "original_total_new_minutes" in instructions

    assert result.adjustment_status == "adjusted"

    assert result.final.requires_adjustment is False

    assert result.stored is False

    assert llm.generate.call_count == 2


@pytest.mark.parametrize("buffer_percent", [0, 35, 100])
@pytest.mark.parametrize("fallback", [False, True])
def test_server_buffer_survives_adjustment_and_fallback(buffer_percent, fallback):
    from app.services.planning_service import compute_load

    request = make_request(available=120, remaining=90, second_available=120)
    request.buffer_percent = buffer_percent
    draft = make_draft(0)
    draft.plans[0].tasks = [make_task(25), make_task(25), make_task(30, WEEK_2)]
    responses = [draft.model_dump_json()]
    responses.extend([adjustment_json(50), adjustment_json(40)] if fallback else [adjustment_json(25)])
    result, llm = run_planner(request, responses)
    assert isinstance(result, PlannerAdjustmentResult)
    assert result.adjustment_status == "adjusted"
    assert result.fallback_used is fallback
    payload = json.loads(llm.generate.call_args_list[0].args[0][1]["content"])
    assert payload["buffer_percent"] == buffer_percent
    assert payload["weekly_limits"][0]["preferred_new_minutes"] == max(0, 120 * (100 - buffer_percent) // 100 - 90)
    assert payload["weekly_limits"][0]["max_new_minutes"] == 30
    for checked in (result.initial, result.final):
        for week in checked.weekly_results:
            figures = compute_load(week.available_minutes, week.remaining_minutes, buffer_percent)
            assert all(getattr(week, key) == value for key, value in figures.model_dump().items())
    assert result.final.requires_adjustment is False
