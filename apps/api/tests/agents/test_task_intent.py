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


@pytest.mark.parametrize('message, expected', [
    ('오늘 코딩 절반 했어. 40분 정도 걸렸어.', TaskReport('코딩', 'partial', 50, 40, performed_on=TODAY)),
    ('어제 자료 조사 완료했어. 1시간 20분 걸렸어.', TaskReport('자료 조사', 'done', actual_minutes=80, performed_on=date(2026, 12, 14))),
    ('오늘은 피곤해서 코딩 못 했어', TaskReport('코딩', 'observation', reason='피곤해서', note='못 했어', performed_on=TODAY)),
    ('코딩 완료했어. 생각보다 오래 걸렸어', TaskReport('코딩', 'done', note='생각보다 오래 걸렸어')),
    ('생각보다 오래 걸렸어', TaskReport('', 'observation', note='생각보다 오래 걸렸어')),
    ('1시간 20분 걸렸어', TaskReport('', 'observation', actual_minutes=80)),
    ('코딩 아직 안 끝났는데 거의 다 했어', TaskReport('코딩', 'clarify_percent')),
    ('아직 안 끝났는데 거의 다 했어', TaskReport('', 'clarify_percent')),
])
def test_natural_progress_metadata(message, expected):
    assert parse_task_turn(message, TODAY) == expected


@pytest.mark.parametrize('message', [
    '코딩 완료했어. 발표도 완료했어', '코딩 완료했어. 20분 걸렸어. 40분 걸렸어',
    '코딩 완료했어. 100000시간 걸렸어', '2026-12-16 코딩 끝냈어',
    '코딩 완료했어？', '만약 코딩 완료했어', '코딩 끝냈다고 말했어',
    '코딩 완료했어. 예상 시간 90분으로 바꿔줘', '목표: 코딩 완료했어',
])
def test_no_unsafe_report(message):
    assert parse_task_turn(message, TODAY) is None


def test_explicit_progress_and_availability_compound():
    from app.agents.task_chat import parse_progress_availability
    from app.agents.replan_chat import AvailabilityIntent
    report, availability = parse_progress_availability('자료 조사는 절반 했고 이번 주엔 4시간밖에 못 써', TODAY)
    assert report == TaskReport('자료 조사는', 'partial', 50)
    assert availability == AvailabilityIntent(date(2026, 12, 14), 240)
    assert parse_progress_availability('자료 조사는 거의 다 했고 이번 주엔 4시간밖에 못 써', TODAY) is None
    assert parse_progress_availability('자료 조사는 절반 했고 이번 주 시간이 반으로 줄었어', TODAY) is None


@pytest.mark.parametrize('raw, expected', [
    ('{"report":"코딩 완료했어"}', '코딩 완료했어'),
    ('{"report":null}', None),
    ('{"report":"코딩 완료했어","task_id":99}', None),
    ('{"report":"코딩 완료했어?"}', None),
    ('{"report":"코딩 미뤄줘"}', None),
    ('{"report":"완료했어"}', None),
    ('not json', None),
])
def test_real_model_suggestion_is_only_validated_text(raw, expected):
    from app.agents.progress_interpreter import suggest_report

    class FakeLLM:
        def generate(self, messages):
            assert '실행이나 저장을 지시하지 않는다' in messages[0]['content']
            return raw

    assert suggest_report('코딩 작업 정리했어', TODAY, FakeLLM()) == expected


def test_observation_service_dispatch_preserves_metadata(monkeypatch):
    """DB 드라이버 없이도 B1 호출 계약을 검사하는 단위 테스트."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.services import conversation_service, progress_service
    from app.repositories import progress_repository

    task = SimpleNamespace(id=1, title='코딩', status='todo', progress_percent=0)
    latest = AsyncMock(return_value=None)
    observe = AsyncMock(return_value=SimpleNamespace(event_id=12, task=task))
    record = AsyncMock()
    monkeypatch.setattr(progress_repository, 'latest_event', latest)
    monkeypatch.setattr(progress_service, 'record_observation_locked', observe)
    monkeypatch.setattr(progress_service, 'record_locked', record)
    intent = parse_task_turn('오늘은 피곤해서 코딩 못 했어', TODAY)
    content, blocks, accepted = asyncio.run(conversation_service._prepare_task_report_locked(
        'db', 'user', SimpleNamespace(id=1), [task], intent, TODAY))
    assert accepted and '기존 상태와 진행률은 유지' in content
    assert blocks[0].ref == {'task_id': 1, 'progress_event_id': 12}
    observe.assert_awaited_once_with('db', 'user', 1, note='못 했어', reason='피곤해서', actual_minutes=None, performed_on=TODAY)
    record.assert_not_awaited()


def test_other_subject_and_future_report_do_not_auto_write():
    assert parse_task_turn('친구가 피곤해서 코딩 못 했어', TODAY) is None
    assert parse_task_turn('내일 코딩 완료했어', TODAY) is None
