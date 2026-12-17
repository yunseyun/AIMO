from datetime import date

import pytest

from app.agents.task_chat import TaskQuery, TaskReport, parse_task_turn, task_ref

TODAY = date(2026, 12, 15)


def test_week_query_and_today_recommendation():
    assert parse_task_turn('이번 주 할 일 알려줘', TODAY) == TaskQuery(date(2026, 12, 14))
    assert parse_task_turn('다음 주 작업 보여줘', TODAY) == TaskQuery(date(2026, 12, 21))
    assert parse_task_turn('오늘 뭐 해야 해?', TODAY) == TaskQuery(date(2026, 12, 14), True)


def test_explicit_progress_fields():
    assert parse_task_turn('논문 읽기를 끝냈어', TODAY) == TaskReport('논문 읽기를', 'done')
    assert parse_task_turn('작업 #12 70% 했어', TODAY).progress().percent == 70
    assert parse_task_turn('이거 절반 정도 했어', TODAY).progress().percent == 50
    assert parse_task_turn('작업 #12 건너뛸래', TODAY).progress().status == 'skipped'
    assert parse_task_turn('작업 #12 완료했어', TODAY).progress().actual_minutes is None


def test_uncertain_and_postpone_do_not_write():
    for message in ('이거 거의 다 했어', '논문 읽기 0% 했어', '논문 읽기 100% 정도 했어', '이 작업 미뤄줘'):
        report = parse_task_turn(message, TODAY)
        assert report.kind in ('clarify_percent', 'postpone_request')
        with pytest.raises(ValueError):
            report.progress()


def test_no_write_for_negation_questions_or_goal_fields():
    for message in ('논문 읽기 못 끝냈어', '논문 읽기 안 끝냈어', '논문 읽기 끝냈어?', '목표: 논문 읽기 끝냈어', '논문 읽기 끝냈어\n다른 작업도 끝냈어'):
        assert parse_task_turn(message, TODAY) is None


def test_single_task_reference_only():
    block = {'type': 'task_card', 'ref': {'task_id': 12}}
    assert task_ref([block]) == 12
    assert task_ref([block, block]) is None
    assert task_ref([{'type': 'task_card', 'ref': {'task_id': True}}]) is None
    assert task_ref([]) is None
