from datetime import date
import json

import pytest

from app.agents.adjuster import AdjusterContext, AdjusterTask, recommend


class FakeLLM:
    def __init__(self, raw):
        self.raw = raw
        self.messages = []

    def generate(self, messages):
        self.messages = messages
        return self.raw


def context():
    return AdjusterContext(date(2026, 12, 14), 180, 270, (
        AdjusterTask(1, '긴 작업', '목표 A', '2026-12-15', '마일스톤', 120, 'todo', 0),
        AdjusterTask(2, '짧은 작업', '목표 B', None, None, 90, 'todo', 0),
        AdjusterTask(3, '진행 중', '목표 B', None, None, 120, 'partial', 50),
    ))


def test_llm_can_choose_shorter_task_and_receives_grounded_context():
    llm = FakeLLM('{"task_ids":[2]}')
    assert recommend(context(), '이번 주 가용 시간: 3시간', llm).task_ids == (2,)
    payload = json.loads(llm.messages[1]['content'])
    assert payload['tasks'][0]['deadline'] == '2026-12-15'
    assert payload['tasks'][2]['progress_percent'] == 50
    assert payload['remaining'] == 270


@pytest.mark.parametrize('raw', ['{"task_ids":[999]}', '{"task_ids":[3]}', '{"task_ids":[2,2]}',
    '{"task_ids":[1,2]}', '{"task_ids":["2"]}', '{"task_ids":[2],"action":"approve"}', 'not json', '{"task_ids":[]}'])
def test_invalid_recommendations_never_pass(raw):
    assert recommend(context(), '조정해줘', FakeLLM(raw)).task_ids is None


def test_no_model_call_when_no_overload_or_not_enough_eligible():
    from dataclasses import replace
    for ctx in (replace(context(), available=300), replace(context(), available=0)):
        llm = FakeLLM('{"task_ids":[2]}')
        assert recommend(ctx, '조정해줘', llm).task_ids is None
        assert not llm.messages


def test_near_deadline_is_protected_if_other_work_can_cover_excess():
    assert recommend(context(), '이번 주 시간 줄었어', FakeLLM('{"task_ids":[1]}')).task_ids is None
    assert recommend(context(), '이번 주 시간 줄었어', FakeLLM('{"task_ids":[2]}')).task_ids == (2,)
