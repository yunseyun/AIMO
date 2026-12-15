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
