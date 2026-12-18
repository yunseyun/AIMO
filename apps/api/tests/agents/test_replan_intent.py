from datetime import date

from app.agents.replan_chat import (
    AvailabilityIntent, ChangeIntent, ClarifyIntent, RefreshIntent,
    ReplanCandidate, choose_postponements, parse_replan_turn,
)

TODAY = date(2026, 12, 15)
WEEK = date(2026, 12, 14)


def test_absolute_and_relative_availability():
    assert parse_replan_turn('이번 주 가용 시간: 4시간', TODAY) == AvailabilityIntent(WEEK, 240)
    assert parse_replan_turn('이번 주 팀플 때문에 4시간밖에 못 써', TODAY) == AvailabilityIntent(WEEK, 240)
    assert parse_replan_turn('이번 주 팀플 때문에 시간이 반으로 줄었어', TODAY) == AvailabilityIntent(WEEK, None)
    assert parse_replan_turn('다음 주 가용 시간: 6시간', TODAY) == AvailabilityIntent(date(2026, 12, 21), 360)


def test_change_and_refresh():
    assert parse_replan_turn('논문 읽기 미뤄줘', TODAY) == ChangeIntent('논문 읽기', 'postpone')
    assert parse_replan_turn('논문 읽기 예상 시간 90분으로 바꿔줘', TODAY) == ChangeIntent('논문 읽기', 'set_minutes', 90)
    assert parse_replan_turn('바뀐 계획으로 다시 조정해 줘', TODAY) == RefreshIntent()
    assert parse_replan_turn('논문 읽기 완료했어', TODAY) is None
    assert parse_replan_turn('이번 주 가용 시간 알려줘', TODAY) is None


def test_ambiguous_or_compound_request_does_not_guess():
    assert isinstance(parse_replan_turn('자료 조사는 절반 했고 이번 주엔 4시간밖에 못 써', TODAY), ClarifyIntent)
    assert isinstance(parse_replan_turn('이번 주 가용 시간: 999시간', TODAY), ClarifyIntent)
    assert isinstance(parse_replan_turn('논문 읽기 미뤘어', TODAY), ClarifyIntent)
    assert parse_replan_turn('논문 읽기 미뤄줘?', TODAY) is None


def test_postponement_uses_only_unstarted_and_actual_limit():
    candidates = [ReplanCandidate(1, 90, 'partial', 50), ReplanCandidate(2, 120, 'todo', 0),
                  ReplanCandidate(3, 90, 'todo', 0), ReplanCandidate(4, 500, 'done', 100)]
    assert choose_postponements(candidates, available=240, remaining=255) == [2]
    assert choose_postponements(candidates, available=240, remaining=210) == []
    assert choose_postponements(candidates, available=40, remaining=255) == []


def test_reassignment_and_relative_reduction():
    from app.agents.replan_chat import proposal_decision
    next_week = date(2026, 12, 21)
    assert parse_replan_turn('코딩 다음 주로 옮겨줘', TODAY) == ChangeIntent('코딩', 'assign_week', week=next_week)
    assert parse_replan_turn('코딩 2026-12-21 주로 배정해줘', TODAY) == ChangeIntent('코딩', 'assign_week', week=next_week)
    assert isinstance(parse_replan_turn('코딩 2026-12-22 주로 옮겨줘', TODAY), ClarifyIntent)
    assert isinstance(parse_replan_turn('코딩 2026-12-07 주로 옮겨줘', TODAY), ClarifyIntent)
    assert parse_replan_turn('다음 주 계획 조정해줘', TODAY) == RefreshIntent(False, next_week)
    assert parse_replan_turn('이번 주 가용 시간: 2시간 30분', TODAY) == AvailabilityIntent(WEEK, 150)
    assert parse_replan_turn('이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘', TODAY) == AvailabilityIntent(WEEK, 240)
    assert parse_replan_turn('이번 주 시간이 2시간 줄었어', TODAY) == AvailabilityIntent(WEEK, None, 120)
    assert isinstance(parse_replan_turn('이번 주 시간이 너무 부족해', TODAY), ClarifyIntent)
    assert proposal_decision('그렇게 해줘') == 'approve'
    assert proposal_decision('조정안 거절해줘') == 'reject'
    for text in ('그렇게 해줘?', '조정안 승인해줘 그리고 다른 작업 완료했어', '승인하지 마'):
        assert proposal_decision(text) is None


def test_deadline_sensitive_mock_and_no_unnecessary_deferrals():
    tasks = [ReplanCandidate(1, 180, 'todo', 0, TODAY),
             ReplanCandidate(2, 100, 'todo', 0, date(2026, 12, 31)),
             ReplanCandidate(3, 40, 'todo', 0)]
    assert choose_postponements(tasks, available=220, remaining=320) == [2]
    assert choose_postponements(tasks, available=180, remaining=320) == [3, 2]


def test_alternative_postponements_excludes_at_least_one_previous_candidate():
    from app.agents.replan_chat import AlternativeIntent, alternative_postponements
    tasks = [ReplanCandidate(1, 120, 'todo', 0), ReplanCandidate(2, 120, 'todo', 0),
             ReplanCandidate(3, 120, 'partial', 50)]
    assert parse_replan_turn('다른 조정안 보여줘', TODAY) == AlternativeIntent()
    assert alternative_postponements(tasks, (1,), available=180, remaining=300) == [[2]]
    assert alternative_postponements(tasks, (1, 2), available=60, remaining=300) == []
