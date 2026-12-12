"""목표 초안 생성 및 표시 테스트. 실제 API 호출 없음."""
from datetime import date

import pytest
from pydantic import ValidationError

from app.agents.goal_draft import GoalDraftNotReady, build_goal_draft, render_goal_draft
from app.agents.goal_schemas import GoalCandidate, GoalSettingState


def candidate(**changes):
    values = dict(candidate_id="candidate-1", title="프로젝트 완성",
                  completion_criteria="데모 완성", deadline_status="undecided")
    values.update(changes)
    return GoalCandidate(**values)


def test_build_draft():
    state = GoalSettingState(candidates=[candidate()])
    result = build_goal_draft(state)
    assert result.drafts[0].status == "pending"
    assert result.to_state() == state


@pytest.mark.parametrize("changes", [dict(title=None), dict(completion_criteria=None), dict(deadline_status="unanswered")])
def test_missing_required(changes):
    with pytest.raises(GoalDraftNotReady):
        build_goal_draft(GoalSettingState(candidates=[candidate(**changes)]))


def test_empty_state():
    with pytest.raises(GoalDraftNotReady):
        build_goal_draft(GoalSettingState())


def test_multiple_candidates():
    state = GoalSettingState(candidates=[candidate(), candidate(candidate_id="candidate-2", title="토익")])
    result = build_goal_draft(state)
    assert [d.candidate_id for d in result.drafts] == ["candidate-1", "candidate-2"]
    text = render_goal_draft(result).content
    assert "1. 프로젝트 완성" in text and "2. 토익" in text


def test_partial_readiness():
    state = GoalSettingState(candidates=[candidate(), candidate(candidate_id="candidate-2", title=None)])
    with pytest.raises(GoalDraftNotReady):
        build_goal_draft(state)


def test_undecided_deadline():
    assert "기한: 미정" in render_goal_draft(build_goal_draft(GoalSettingState(candidates=[candidate()]))).content


def test_specified_deadline():
    state = GoalSettingState(candidates=[candidate(deadline_status="specified", deadline=date(2026, 12, 31))])
    assert "2026-12-31" in render_goal_draft(build_goal_draft(state)).content


def test_zero_availability():
    state = GoalSettingState(candidates=[candidate(weekly_available_minutes=0)])
    assert "0분" in render_goal_draft(build_goal_draft(state)).content


def test_optional_fields():
    state = GoalSettingState(candidates=[candidate(description="웹 서비스", priority="높음", current_level="기초")])
    text = render_goal_draft(build_goal_draft(state)).content
    assert all(value in text for value in ("웹 서비스", "높음", "기초"))


def test_unknown_optional_fields_not_invented():
    text = render_goal_draft(build_goal_draft(GoalSettingState(candidates=[candidate()]))).content
    assert "가용 시간" not in text and "우선순위" not in text


def test_model_content_not_used():
    result = build_goal_draft(GoalSettingState(candidates=[candidate()]))
    result.content = "저장 완료!"
    text = render_goal_draft(result).content
    assert "저장 완료!" not in text and "아직 저장하지 않은" in text


def test_no_mutation():
    state = GoalSettingState(candidates=[candidate()])
    snapshot = state.model_dump()
    result = build_goal_draft(state)
    render_goal_draft(result)
    assert state.model_dump() == snapshot


def test_invalid_mutated_draft_rejected():
    result = build_goal_draft(GoalSettingState(candidates=[candidate()]))
    result.drafts[0].status = "approved"
    with pytest.raises(ValidationError):
        render_goal_draft(result)
