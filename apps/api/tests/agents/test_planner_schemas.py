
"""Planner 입력·출력 스키마 및 프롬프트 구성 테스트."""

from datetime import date
import json

import pytest
from pydantic import ValidationError

from app.agents.goal_schemas import GoalDraft

from app.agents.planner_schemas import (
    PLANNER_RESPONSE_ADAPTER,
    GoalPlanDraft,
    MilestoneDraft,
    PlannerDraftResponse,
    PlannerRequest,
    TaskDraft,
    WeeklyPlanningContext,
    validate_planner_draft,
)

from app.agents.prompts.planner import (
    build_planner_messages,
)


# ==================================================
# 1. 공통 테스트 데이터
# ==================================================

def make_request(available=480, confirmed=True):

    return PlannerRequest(
        goals=[
            GoalDraft(
                candidate_id="candidate-1",
                title="프로젝트 완성",
                completion_criteria="데모 완성",
                deadline_status="undecided",
            )
        ],
        semester_start=date(2026, 9, 1),
        semester_end=date(2026, 12, 31),
        reference_date=date(2026, 11, 25),
        weekly_context=[
            WeeklyPlanningContext(
                week_start=date(2026, 11, 23),
                available_minutes=available,
                availability_confirmed=confirmed,
                remaining_minutes=120,
            ),
            WeeklyPlanningContext(
                week_start=date(2026, 11, 30),
                available_minutes=None,
                availability_confirmed=None,
                remaining_minutes=0,
            ),
        ],
    )


def make_draft(**changes):

    data = {
        "title": "주제 조사",
        "est_minutes": 60,
        "done_criteria": "후보 3개 작성",
        "milestone_index": 0,
        "week_start": date(2026, 11, 23),
    }

    data.update(changes)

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
                tasks=[TaskDraft(**data)],
            )
        ],
        confirmation_items=[],
        notes=[],
    )


# ==================================================
# 2. 정상 데이터 검증
# ==================================================

def test_valid_draft():

    request = make_request()
    draft = make_draft()

    assert validate_planner_draft(request, draft) == draft

    assert request.goals[0].deadline is None

    assert request.max_month_index(request.goals[0]) == 2

    assert (
        PLANNER_RESPONSE_ADAPTER.validate_json(
            draft.model_dump_json()
        )
        == draft
    )


# ==================================================
# 3. 잘못된 작업 데이터 검증
# ==================================================

@pytest.mark.parametrize(
    "changes",
    [
        {"est_minutes": 0},
        {"est_minutes": -1},
        {"est_minutes": "60"},
        {"done_criteria": " "},
        {"milestone_index": 1},
        {"week_start": date(2026, 11, 24)},
    ],
)
def test_invalid_task(changes):

    with pytest.raises(ValidationError):
        make_draft(**changes)


# ==================================================
# 4. 허용 주차 검증
# ==================================================

def test_far_future_task():

    with pytest.raises(ValueError):
        validate_planner_draft(
            make_request(),
            make_draft(
                week_start=date(2026, 12, 7)
            ),
        )


# ==================================================
# 5. 가용 시간 검증
# ==================================================

def test_zero_availability():

    with pytest.raises(ValueError):
        validate_planner_draft(
            make_request(0),
            make_draft(),
        )


def test_unknown_availability_is_not_zero():

    draft = make_draft(
        week_start=date(2026, 11, 30)
    )

    assert (
        validate_planner_draft(
            make_request(),
            draft,
        )
        == draft
    )


# ==================================================
# 6. 입력 목표와 결과의 일관성
# ==================================================

def test_wrong_candidate():

    draft = make_draft()

    draft.plans[0].candidate_id = "invented-id"

    with pytest.raises(ValueError):
        validate_planner_draft(
            make_request(),
            draft,
        )


def test_month_out_of_range():

    draft = make_draft()

    draft.plans[0].milestones[0].month_index = 3

    with pytest.raises(ValueError):
        validate_planner_draft(
            make_request(),
            draft,
        )


def test_missing_week_context():

    payload = make_request().model_dump()

    payload["weekly_context"] = (
        payload["weekly_context"][:1]
    )

    with pytest.raises(ValidationError):
        PlannerRequest.model_validate(payload)


# ==================================================
# 7. 프롬프트 구성 검증
# ==================================================

def test_messages():

    messages = build_planner_messages(
        make_request()
    )

    assert [
        message["role"]
        for message in messages
    ] == ["developer", "user"]

    assert "JSON Schema" in messages[0]["content"]

    payload = json.loads(
        messages[1]["content"]
    )

    assert payload["allowed_week_starts"] == [
        "2026-11-23",
        "2026-11-30",
    ]

    assert (
        payload["goal_limits"][0]["max_month_index"]
        == 2
    )

    assert (
        payload["weekly_context"][1]["available_minutes"]
        is None
    )
