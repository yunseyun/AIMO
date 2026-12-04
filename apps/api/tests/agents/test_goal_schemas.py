"""목표 설정 AI 내부 스키마 검증 테스트."""

from datetime import date

import pytest
from pydantic import ValidationError

from app.agents.goal_schemas import (
    GOAL_SETTING_RESPONSE_ADAPTER,
    GoalCandidate,
    GoalDraft,
    GoalDraftResponse,
    GoalQuestionResponse,
    GoalSettingState,
)


def make_candidate(**changes):
    data = {"candidate_id": "candidate-1", "title": "프로젝트 완성"}
    data.update(changes)
    return GoalCandidate(**data)


def make_ready_candidate(**changes):
    data = {"completion_criteria": "작동하는 데모 완성",
            "deadline_status": "undecided"}
    data.update(changes)
    return make_candidate(**data)


def test_candidate_missing_fields():
    candidate = make_candidate()
    assert candidate.required_missing_fields() == ["completion_criteria", "deadline"]
    assert candidate.description is None


def test_empty_state():
    assert GoalSettingState().candidates == []


def test_multiple_candidates():
    state = GoalSettingState(candidates=[
        make_candidate(), make_candidate(candidate_id="candidate-2", title="공모전 참가")
    ])
    assert len(state.candidates) == 2


def test_duplicate_candidates():
    with pytest.raises(ValidationError):
        GoalSettingState(candidates=[make_candidate(), make_candidate()])


@pytest.mark.parametrize("field", ["title", "completion_criteria"])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_draft_required_fields(field, value):
    data = make_ready_candidate().model_dump()
    data[field] = value
    with pytest.raises(ValidationError):
        GoalDraft.model_validate(data)


def test_valid_draft():
    draft = GoalDraft.from_candidate(make_ready_candidate())
    assert draft.status == "pending"
    assert draft.deadline is None
    assert draft.required_missing_fields() == []


def test_unanswered_deadline_blocks_draft():
    with pytest.raises(ValidationError):
        GoalDraft.from_candidate(make_ready_candidate(deadline_status="unanswered"))


def test_undecided_deadline_not_missing():
    assert "deadline" not in make_ready_candidate().missing_fields()


def test_specified_deadline():
    candidate = make_ready_candidate(deadline_status="specified", deadline=date(2026, 12, 31))
    assert GoalDraft.from_candidate(candidate).goal_fields()["deadline"] == "2026-12-31"


@pytest.mark.parametrize("status, deadline", [
    ("unanswered", date(2026, 12, 31)),
    ("undecided", date(2026, 12, 31)),
    ("specified", None),
])
def test_deadline_status_mismatch(status, deadline):
    with pytest.raises(ValidationError):
        make_candidate(deadline_status=status, deadline=deadline)


def test_json_date():
    candidate = GoalCandidate.model_validate_json(
        '{"candidate_id":"candidate-1","deadline_status":"specified","deadline":"2026-12-31"}'
    )
    assert candidate.deadline == date(2026, 12, 31)


@pytest.mark.parametrize("value", ["2026-02-30", "invalid"])
def test_invalid_json_date(value):
    import json
    with pytest.raises(ValidationError):
        GoalCandidate.model_validate_json(json.dumps({
            "candidate_id": "candidate-1", "deadline_status": "specified", "deadline": value
        }))


def test_zero_available_minutes():
    candidate = make_candidate(weekly_available_minutes=0)
    assert candidate.weekly_available_minutes == 0
    assert "weekly_available_minutes" not in candidate.missing_fields()


@pytest.mark.parametrize("value", [-1, "60", True, 1.5])
def test_invalid_available_minutes(value):
    with pytest.raises(ValidationError):
        make_candidate(weekly_available_minutes=value)


def test_deferred_field():
    candidate = make_ready_candidate(deferred_fields=["priority"])
    assert "priority" not in candidate.missing_fields()
    assert candidate.priority is None


@pytest.mark.parametrize("changes", [
    {"priority": "높음", "deferred_fields": ["priority"]},
    {"deferred_fields": ["priority", "priority"]},
    {"deferred_fields": ["title"]},
])
def test_invalid_deferred_fields(changes):
    with pytest.raises(ValidationError):
        make_candidate(**changes)


def test_question_response():
    response = GOAL_SETTING_RESPONSE_ADAPTER.validate_python({
        "type": "goal_question", "content": "완료 기준은 무엇인가요?",
        "state": {"candidates": [make_candidate().model_dump()]},
        "candidate_id": "candidate-1", "field": "completion_criteria"
    })
    assert isinstance(response, GoalQuestionResponse)


@pytest.mark.parametrize("candidate_id, field", [
    ("unknown", "completion_criteria"), ("candidate-1", "title"),
    ("candidate-1", "deadline"), ("candidate-1", "priority"),
])
def test_invalid_question(candidate_id, field):
    state = GoalSettingState(candidates=[make_ready_candidate(deferred_fields=["priority"])])
    with pytest.raises(ValidationError):
        GoalQuestionResponse(content="질문", state=state, candidate_id=candidate_id, field=field)


def test_draft_response_round_trip():
    state = GoalSettingState(candidates=[make_ready_candidate(),
        make_ready_candidate(candidate_id="candidate-2", title="공모전 참가")])
    response = GoalDraftResponse.from_state(state, content="목표 초안을 확인해 주세요.")
    parsed = GOAL_SETTING_RESPONSE_ADAPTER.validate_json(response.model_dump_json())
    assert isinstance(parsed, GoalDraftResponse)
    assert parsed.to_state() == state


def test_incomplete_state_blocks_draft_response():
    with pytest.raises(ValidationError):
        GoalDraftResponse.from_state(GoalSettingState(candidates=[make_candidate()]), content="초안")


def test_empty_draft_response():
    with pytest.raises(ValidationError):
        GoalDraftResponse(content="초안", drafts=[])


def test_duplicate_draft_response():
    draft = GoalDraft.from_candidate(make_ready_candidate())
    with pytest.raises(ValidationError):
        GoalDraftResponse(content="초안", drafts=[draft, draft])


@pytest.mark.parametrize("payload", [
    {"type": "unknown", "content": "잘못된 응답"},
    {"type": "goal_question", "content": "질문", "drafts": []},
    {"type": "goal_draft", "content": "초안", "state": {"candidates": []}},
])
def test_invalid_response_type(payload):
    with pytest.raises(ValidationError):
        GOAL_SETTING_RESPONSE_ADAPTER.validate_python(payload)


def test_cannot_mark_draft_approved():
    with pytest.raises(ValidationError):
        GoalDraft.model_validate({**make_ready_candidate().model_dump(), "status": "approved"})


def test_goal_fields_exclude_internal_data():
    draft = GoalDraft.from_candidate(make_ready_candidate(priority="높음", weekly_available_minutes=120))
    assert set(draft.goal_fields()) == {"title", "description", "completion_criteria", "deadline"}


def test_database_id_not_allowed():
    with pytest.raises(ValidationError):
        make_candidate(goal_id=1)
