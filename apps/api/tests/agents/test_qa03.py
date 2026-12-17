"""QA regressions and telemetry: no external network or live credentials."""
from datetime import date
from types import SimpleNamespace as NS
import json
import pytest

from scripts.qa_metrics import Metrics, estimate_cost
from scripts.evaluate_ai import aggregate
from app.agents.replan_chat import ClarifyIntent, parse_replan_turn, proposal_decision
from app.agents.reflector import parse_review_turn, followup_text, render, default_focus
from tests.agents.test_reflector import context

TODAY=date(2026,12,18)

@pytest.mark.parametrize('text',['조정안 승인하지 마','조정안 아직 승인하지 마세요','조정안 승인 보류해 줘요'])
def test_hold_is_not_approval_or_rejection(text):
    assert proposal_decision(text) is None
    assert parse_replan_turn(text,TODAY)==ClarifyIntent(hold=True)

@pytest.mark.parametrize('text,week',[('이번 주는 어땠어?',date(2026,12,14)),('지난 주는 어땠어?',date(2026,12,7))])
def test_review_variants(text,week):
    assert parse_review_turn(text,TODAY).week==week


def test_basis_does_not_repeat_next_action_or_entire_report():
    c=context(); narrative=render(c,default_focus(c)); basis=followup_text(narrative,'basis')
    assert '기록 #1' in basis and '다음 주 한 가지 제안' not in basis
    assert '한 줄 요약' not in basis and len(basis)<len(narrative)
    assert '개별 근거는 분리되어 있지' in followup_text('이전 리포트','basis')


def test_metrics_records_usage_error_and_budget_without_text():
    m=Metrics(2,RuntimeError)
    def ok(**kwargs): return NS(status='completed',usage=NS(input_tokens=100,output_tokens=20),output_text='secret')
    def fail(**kwargs): raise RuntimeError('secret endpoint')
    m.create('planner',ok,input='secret')
    with pytest.raises(RuntimeError): m.create('goal_setting',fail,input='secret')
    with pytest.raises(RuntimeError): m.create('agent_llm',ok)
    s=m.summary()
    assert s['response_attempts']==2 and s['response_denied']==1
    assert s['usage_known_calls']==1 and s['usage_missing_calls']==1
    assert s['input_tokens_known']==100 and s['output_tokens_known']==20
    assert s['status_counts']=={'completed':1,'error':1}
    assert 'secret' not in json.dumps(s)
    assert estimate_cost(s,1,2) is None


def test_zero_budget_never_executes():
    m=Metrics(0,RuntimeError)
    with pytest.raises(RuntimeError): m.create('planner',lambda **kw:pytest.fail('network'))
    assert m.summary()['response_attempts']==0


def test_usage_absence_not_zero_and_price_only_when_known():
    m=Metrics(1,RuntimeError)
    m.create('planner',lambda **kw:NS(status='completed',usage={'input_tokens':1000,'output_tokens':500}))
    assert estimate_cost(m.summary(),2,4)==.004
    assert estimate_cost(m.summary(),None,None) is None
    n=Metrics(1,RuntimeError); n.create('planner',lambda **kw:NS(status='completed',usage=None))
    assert estimate_cost(n.summary(),2,4) is None


def test_repeat_counts_failures_and_unexecuted_runs():
    base={'cases_passed':['A'],'passed':True,'client_attempts':1,'elapsed_seconds':2,'chat_seconds':[.2,.4],**Metrics(1,RuntimeError).summary()}
    report=aggregate([base,dict(base,passed=False,cases_passed=['A','B'])],3,'real',30,1,2)
    assert report['passed_runs']==1 and report['executed_runs']==2 and not report['all_passed']
    assert report['case_pass_counts']=={'A':2,'B':1} and report['estimated_usd'] is None
    assert report['chat_latency']['p95_seconds']==.4
