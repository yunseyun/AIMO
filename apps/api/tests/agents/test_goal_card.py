import pytest
from datetime import date
from app.agents.chat_availability import explicit_availability
from app.agents.goal_schemas import GoalCandidate, GoalSettingState
from app.agents.goal_card import build_card, planning_input
from app.agents.planner_state import PendingPlannerPlan, build_planner_request
from app.agents.planner_schemas import PlannerDraftResponse
from app.agents.tools.planner_capacity import check_draft_capacity
from app.agents.planner_adjustment import PlannerAdjustmentResult
from app.schemas.goal_onboarding import GoalPlanningSnapshot, PlanningWeek
from app.services.goal_onboarding_service import assess

DAY = date(2026, 12, 21)


@pytest.mark.parametrize("buffer_percent, expected_status", [(0, "within"), (20, "using_buffer"), (35, "using_buffer"), (100, "using_buffer")])
def test_goal_card_combines_multiple_candidates_and_load(buffer_percent, expected_status):
    snapshot = GoalPlanningSnapshot(semester_id=1, semester_start=DAY, semester_end=DAY,
        reference_date=DAY, plan_version=2, buffer_percent=buffer_percent, weeks=[PlanningWeek(
            week_start=DAY, available_minutes=100, availability_confirmed=True, remaining_minutes=20)])
    state = GoalSettingState(candidates=[GoalCandidate(candidate_id=f"goal-{i}", title=f"목표 {i}",
        completion_criteria="결과물 1개", deadline_status="undecided") for i in range(2)])
    request = build_planner_request(state, planning_input(snapshot), reference_date=DAY)
    assert request.buffer_percent == buffer_percent
    draft = PlannerDraftResponse.model_validate_json(__import__('json').dumps({"type":"planner_draft",
        "plans":[{"candidate_id":f"goal-{i}", "milestones":[{"title":"준비","month_index":1,"completion_criteria":"완료"}],
                  "tasks":[{"title":"작업","est_minutes":35,"done_criteria":"완료","milestone_index":0,"week_start":DAY.isoformat()}]} for i in range(2)],
        "notes":[],"confirmation_items":[]}))
    checked = check_draft_capacity(request, draft, user_id="user-a")
    result = PlannerAdjustmentResult(initial=checked, final=checked, adjustment_status="not_needed", adjustment_attempts=0)
    record, card = build_card(PendingPlannerPlan(request=request, result=result), snapshot)
    assert card.ref["confirmable"] and len(card.ref["goals"]) == 2
    assert card.ref["weekly_load"][0]["remaining_minutes"] == 90
    assert card.ref["weekly_load"][0]["load_status"] == expected_status
    assert checked.weekly_results[0].load_status == expected_status
    assert checked.weekly_results[0].usable_minutes == card.ref["weekly_load"][0]["usable_minutes"]
    # 이전 정책에서 만들어진 초안을 새 정책으로 재발급할 수 없다.
    changed = snapshot.model_copy(update={"buffer_percent": (buffer_percent + 1) % 101})
    with pytest.raises(ValueError, match="맥락"):
        build_card(PendingPlannerPlan(request=request, result=result), changed)
    assert record.goals[0].deadline is None
    assert not assess(record)[1]


def test_explicit_weekly_availability_only():
    assert explicit_availability("이번 주 가용 시간: 8시간", DAY) == (DAY, 480)
    assert explicit_availability("다음 주 가용 시간은 90분이야", DAY) == (date(2026,12,28),90)
    assert explicit_availability("이번 주 코딩에 8시간 필요해", DAY) is None
    assert explicit_availability("2026-12-22 가용 시간: 60분", DAY) is None
