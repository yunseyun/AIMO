from datetime import date
from types import SimpleNamespace
import json
import pytest

from app.agents.reflector import (Achievement, Evidence, NextTask, ReviewContext, ReviewIntent,
    choose_focus, default_focus, parse_review_turn, render, validate_focus, Focus, followup_text, without_review_turns)

TODAY = date(2026,12,18)
WEEK = date(2026,12,14)

@pytest.mark.parametrize('text,week', [('이번 주 나 어땠어?', WEEK), ('이번 주 회고하기', WEEK),
    ('이번 주 정리해줘', WEEK), ('지난주 회고해줘', date(2026,12,7)),
    ('2026-12-07 주 회고하기', date(2026,12,7)), ('주간 회고 만들어줘', WEEK)])
def test_parse(text,week):
    assert parse_review_turn(text,TODAY)==ReviewIntent('generate',week)

@pytest.mark.parametrize('text', ['다음 주 회고하기','2026-12-15 주 회고하기','2026-02-30 주 회고하기','12월 7일 주 회고하기'])
def test_invalid_week(text):
    assert parse_review_turn(text,TODAY)==ReviewIntent('clarify')

@pytest.mark.parametrize('text', ['목표: 이번 주 회고하기','이번 주 회고하기 말고 작업 미뤄줘','친구가 이번 주 회고하기라고 했어',
    '이번 주 회고하지 마','이번 주 할 일 알려줘','이번 주 회고하기; 계획을 변경해줘'])
def test_no_other_intent(text):
    assert parse_review_turn(text,TODAY) is None


def context():
    return ReviewContext(str(WEEK),{'completed_task_count':1,'partial_task_count':1,'postponed_task_count':0,
        'skipped_task_count':0,'completed_est_minutes':120},(
        Evidence(1,1,'코딩','포트폴리오','기능 구현','실행 테스트','done','record',note='생각보다 오래 걸렸어',actual_minutes=75),
        Evidence(2,2,'조사','포트폴리오',None,None,'partial','record',reason='팀플',note='예상보다 오래 걸렸어'),
        Evidence(3,3,'발표','포트폴리오',None,None,'todo','record',reason='수업'),
        Evidence(4,4,'취소한 작업','포트폴리오',None,None,'todo','undo',reason='이전 이유'),
    ),(Achievement('goal',3,'자격증','합격 확인'),),(12,),('코딩은 20분 단위로 나눠서 추천해 줘',),(NextTask(8,'코딩 테스트','프로젝트'),NextTask(9,'발표 준비','공모전')))

class Fake:
    def __init__(self, raw): self.raw=raw;self.calls=0
    def generate(self,messages):
        self.calls+=1
        assert json.loads(messages[1]['content'])['metrics']['completed_est_minutes']==120
        return self.raw


def test_model_selects_grounded_ids_only():
    c=context(); f=Fake('{"result_event_ids":[2],"blocker_event_ids":[3],"next_task_id":9}')
    chosen=choose_focus(c,f)
    assert chosen.result_event_ids==[2] and chosen.next_task_id==9 and f.calls==1
    text=render(c,chosen)
    assert '조사' in text and '수업' in text and '발표 준비' in text and '20분 단위' not in text

@pytest.mark.parametrize('raw',['not json','{"result_event_ids":[999],"blocker_event_ids":[3],"next_task_id":9}',
    '{"result_event_ids":[1,1],"blocker_event_ids":[3],"next_task_id":9}',
    '{"result_event_ids":[4],"blocker_event_ids":[3],"next_task_id":9}',
    '{"result_event_ids":[1],"blocker_event_ids":[4],"next_task_id":9}',
    '{"result_event_ids":[1],"blocker_event_ids":[3],"next_task_id":999}',
    '{"result_event_ids":[true],"blocker_event_ids":[3],"next_task_id":9}',
    '{"result_event_ids":[1],"blocker_event_ids":[3],"next_task_id":9,"completed_task_count":999}'])
def test_invalid_model_fallback(raw):
    c=context(); assert choose_focus(c,Fake(raw))==default_focus(c)


def test_report_actual_vs_estimated_and_uncertainty():
    c=context(); text=render(c,default_focus(c))
    for word in ('실제 소요 시간: 75분','완료 1개','일부 진행 1개','팀플','기록 #2','변경 기록 #12',
                 '달성 확인','20분 단위','아직 확인되지 않았어요','배정을 확정하지 않아요'):
        assert word in text
    assert '취소한 작업' not in text and '이전 이유' not in text and '120분' not in text
    assert '코딩 테스트' in followup_text(text,'next') and '팀플' not in followup_text(text,'next')


def test_no_records_no_llm():
    c=ReviewContext(str(WEEK),dict.fromkeys(context().metrics,0))
    f=Fake(''); focus=choose_focus(c,f)
    assert f.calls==0 and '근거가 부족' in render(c,focus)
    assert '판단할 근거가 충분하지' in render(c,focus)


def test_dated_followup_and_history_exclusion():
    assert parse_review_turn('회고 기준 다음 주 뭐부터 할까?', TODAY)==ReviewIntent('followup',section='next')
    assert parse_review_turn('2026-12-07 주 회고 근거 알려줘',TODAY)==ReviewIntent('followup',date(2026,12,7),'basis')
    user=SimpleNamespace(role='user',ui_blocks=[])
    ai=SimpleNamespace(role='assistant',ui_blocks=[{'type':'review_panel'}])
    ordinary=SimpleNamespace(role='assistant',ui_blocks=[])
    assert without_review_turns([user,ai,user,ordinary])==[user,ordinary]
