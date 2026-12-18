"""Regression tests for the real chat's date and availability inputs."""
from datetime import date
from types import SimpleNamespace

from app.agents.goal_schemas import GoalCandidate, GoalSettingState, GoalQuestionResponse
from app.agents.goal_state import GoalConversationContext
from app.agents.onboarding_feedback import (
    duration_answer, bare_minutes, accepts_suggested_availability,
    legacy_goal_capacity_answer, prefer_weekly_capacity, deadline_answer, goal_duration_text,
)


def test_duration_parser_and_explicit_scope():
    cases = {
        '40시간': 2400,
        '주 40시간': 2400,
        '주간 가용 시간: 40시간': 2400,
        '일주일에 10시간 정도': 600,
        '8시간 30분': 510,
        '0분': 0,
        '평일 하루 5시간, 주말 하루 8시간': 2460,
        '평일 5시간씩 주말 8시간씩': 2460,
        '평일은 하루 5시간이고 주말은 하루 8시간': 2460,
        '평일 합계 5시간, 주말 합계 8시간': 780,
    }
    for text, expected in cases.items():
        assert duration_answer(text) == (expected, None)
        assert bare_minutes(text) == expected
    for text in ('평일 5시간 주말 8시간이야', '평일 하루 5시간 주말 8시간',
                 '10081분', '8시간 75분', '평일 하루 25시간 주말 하루 8시간'):
        minutes, issue = duration_answer(text)
        assert minutes is None and issue
    for text in ('8시간 걸렸어', '작업 #1 40시간', '8시간인가?', '목표에 쓸 수 있는 시간 40시간',
                 '평일 하루 5시간 주말 하루 8시간은 아니야'):
        assert duration_answer(text) == (None, None)
    assert goal_duration_text('목표에 쓸 수 있는 시간 40시간') == '40시간'
    assert goal_duration_text('40시간') is None
    assert accepts_suggested_availability('설정대로')
    assert accepts_suggested_availability('제안대로 할게')
    assert not accepts_suggested_availability('설정대로 하지 마')


def _context(*, deadline=True):
    c = GoalCandidate(candidate_id="candidate-1", title="백준 골드", completion_criteria="골드 티어",
                      deadline_status="undecided" if deadline else "unanswered")
    state = GoalSettingState(candidates=[c])
    question = GoalQuestionResponse(content="이 목표에 참고할 주간 가용 시간은?",
                                   state=state, candidate_id=c.candidate_id, field="weekly_available_minutes")
    return GoalConversationContext(state=state, previous_question=question)


def test_model_optional_question_never_blocks_required_goals():
    context = _context()
    response, next_context = prefer_weekly_capacity(context)
    assert next_context.draft_presented and next_context.state == context.state
    assert next_context.previous_question is None
    assert next_context.state.candidates[0].weekly_available_minutes is None
    assert "실제 주차별" in response.content
    incomplete = _context(deadline=False)
    _, next_context = prefer_weekly_capacity(incomplete)
    assert next_context.previous_question.field == "deadline"
    assert not next_context.draft_presented


def test_recover_previous_goal_capacity_question_without_writing_global_capacity():
    context = _context()
    identity = context.state.candidates[0].candidate_id
    response, unchanged = legacy_goal_capacity_answer("목표에 쓸 수 있는 시간 평일 5시간 주말 8시간이야", context)
    assert "하루 기준인지" in response.content and unchanged == context
    response, updated = legacy_goal_capacity_answer("40시간", unchanged)
    assert updated.draft_presented and updated.previous_question is None
    assert updated.state.candidates[0].candidate_id == identity
    assert updated.state.candidates[0].weekly_available_minutes == 2400
    assert "전체 주차별" in response.content
    _, separate = legacy_goal_capacity_answer("설정대로", context)
    assert separate.draft_presented and separate.state == context.state
    assert legacy_goal_capacity_answer("작업 #1 40시간", context) is None


def test_short_numeric_goal_deadline():
    semester = SimpleNamespace(name="겨울방학", start_date=date(2026, 12, 28), end_date=date(2027, 2, 28))
    assert deadline_answer("2027-2-28까지", semester, date(2026, 12, 18)) == (True, date(2027, 2, 28))
    assert deadline_answer("2027-2-30", semester, date(2026, 12, 18)) == (True, None)
