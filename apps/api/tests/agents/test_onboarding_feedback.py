from datetime import date
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

from app.agents.onboarding_feedback import deadline_answer, bare_minutes, missing_week, availability_question, plan_retry
from app.agents.semester_setting import inferred_period, collect_semester, SemesterCollection
from app.agents.replan_chat import parse_replan_turn, RefreshIntent
from app.agents.reflector import semester_report_target, render_semester_report, parse_review_turn
from app.agents.task_chat import needs_progress_clarification

TODAY=date(2026,12,18)
SEM=NS(name='겨울방학',start_date=date(2026,12,21),end_date=date(2027,2,28))

@pytest.mark.parametrize('message',['겨울방학 끝나기 전까지','학기 끝','방학 종료일까지','27년 2월 28일까지','2월 말까지','2027-02-28','기한: 2월 28일까지'])
def test_relative_or_short_deadline(message):
    assert deadline_answer(message,SEM,TODAY)==(True,SEM.end_date)

@pytest.mark.parametrize('message',['여름방학 끝나기 전까지','2월 29일까지','12월 1일까지','2026-12-19','13월 말까지'])
def test_bad_deadline_asks_instead_of_guessing(message):
    assert deadline_answer(message,SEM,TODAY)==(True,None)

@pytest.mark.parametrize('message',['겨울방학 끝나기 전까지 맞아?','목표 추가하고 싶어','2월 말까지 하고 영어도 공부하고 싶어'])
def test_compound_not_interpreted_as_single_deadline(message):
    assert deadline_answer(message,SEM,TODAY)==(False,None)

@pytest.mark.parametrize('message',['12월 21일부터 2월 28일까지','겨울방학 12월 21일부터 2월 28일까지'])
def test_yearless_cross_year_range(message):
    assert inferred_period(message,TODAY)==(SEM.start_date,SEM.end_date)

@pytest.mark.parametrize('message',['12월 21일부터','12월 21일부터 2월 30일까지','12월 21일부터 2월 28일까지?','2027년 12월 21일부터 2월 28일까지','2026-12-21 12월 21일부터 2월 28일까지','12월 21일부터 2월 28일까지 말고'])
def test_ambiguous_or_invalid_range_not_guessed(message):
    assert inferred_period(message,TODAY) is None

@pytest.mark.parametrize('text,value',[('8시간',480),('일주일에 10시간 정도',600),('0분',0),('10080분',10080),('10081분',None),('8시간인가?',None),('8시간 걸렸어',None)])
def test_bare_minutes(text,value):
    assert bare_minutes(text)==value


def test_missing_week_distinguishes_zero_and_unconfirmed_pattern():
    a=NS(week_start=date(2026,12,21),available_minutes=0,availability_confirmed=True)
    b=NS(week_start=date(2026,12,28),available_minutes=240,availability_confirmed=False)
    assert missing_week(NS(weeks=[a,b]))==b
    assert missing_week(NS(weeks=[a])) is None
    assert '240분' in availability_question(b) and '2026-12-28' in availability_question(b)


def test_quick_buttons():
    assert needs_progress_clarification('못 했어')
    assert parse_replan_turn('계획 조정해 줘',TODAY)==RefreshIntent(False)
    assert parse_review_turn('이번 주 회고하기',TODAY).action=='generate'
    assert plan_retry('계획 짜줘') and plan_retry('뭘 확인해?')
    assert not plan_retry('계획 짜지 마')


def test_semester_report_readonly_render():
    assert semester_report_target('2026년 2학기 회고하기')=='2026년 2학기'
    assert semester_report_target('학기 #7 회고하기')=='#7'
    assert semester_report_target('친구가 겨울방학 회고하기') is None
    m=NS(completed_task_count=2,partial_task_count=1,postponed_task_count=0,skipped_task_count=0,completed_est_minutes=90)
    data=NS(semester=SEM,metrics=m,counted_until=date(2027,1,10),goals=NS(completed=1,total=2),milestones=NS(completed=1,total=3))
    text=render_semester_report(data)
    assert '작업 완료 2개' in text and '목표 달성 확인 1/2개' in text and '실제 시간은 아님' in text
    assert '보상 지급은 하지 않아요' in text
    data.counted_until=None
    assert '아직 학기가 시작하지 않았어요' in render_semester_report(data)


def test_stateful_deadline_and_add_goal():
    pytest.importorskip('openai')
    from app.agents.goal_schemas import GoalCandidate, GoalSettingState
    from app.agents.goal_state import GoalConversationContext
    from app.agents.onboarding_feedback import contextual_goal_turn, goal_question
    c=GoalCandidate(candidate_id='c1',title='토익 800점',completion_criteria='공식 성적표 800점 이상')
    _,ctx=goal_question(GoalSettingState(candidates=[c]),c,'deadline')
    text,updated=contextual_goal_turn('겨울방학 끝나기 전까지',ctx,SEM,TODAY)
    assert updated.draft_presented and updated.state.candidates[0].deadline==SEM.end_date
    assert '최종 카드' in text.content
    text,next_=contextual_goal_turn('목표 추가하고 싶어',updated,SEM,TODAY)
    assert next_.state.candidates[0]==updated.state.candidates[0]
    assert len(next_.state.candidates)==2 and next_.previous_question.field=='title'
    assert '어떤 목표' in text.content
