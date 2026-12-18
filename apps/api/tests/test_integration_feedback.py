"""Regression for the actual UI feedback, using isolated DB and deterministic Mock."""
from datetime import date
from uuid import uuid4
import pytest
from app.services import review_service, conversation_service
from app.agents.chat_state import ChatAgentState
from tests.conftest import USER_A,USER_B,auth
from tests.test_integrated_chat import integrated, send, ref, action

pytestmark=pytest.mark.anyio


async def setup(api):
    r=await api.post('/chat/start',headers=auth(USER_A),json={'request_id':str(uuid4())})
    assert r.status_code==200,r.text
    cid=r.json()['conversation_id']
    await send(api,cid,'학기 이름: 겨울방학')
    sem=ref(await send(api,cid,'12월 21일부터 2월 28일까지'),'semester_card')
    assert (sem['start_date'],sem['end_date'])==('2026-12-21','2027-02-28')
    sid=ref(await action(api,cid,'confirm_semester_draft',sem['draft_id']),'semester_card')['semester_id']
    return cid,sid


async def collect(api,cid,deadline):
    assert '어떤 목표' in (await send(api,cid,'목표 추가하고 싶어'))['content']
    await send(api,cid,'백준 골드 만들기')
    await send(api,cid,'백준 골드5 달성')
    return await send(api,cid,deadline)


async def test_future_semester_week_question_and_auto_resume(integrated,session_factory):
    api,_=integrated
    cid,_=await setup(api)
    await send(api,cid,'이번 주 가용 시간: 480분')
    r=await collect(api,cid,'겨울방학 끝나기 전까지')
    assert '가용 시간 확인: 2026-12-21' in r['content'] and '2027-02-28' in r['content'] and not r['ui_blocks']
    assert '가용 시간 확인: 2026-12-21' in (await send(api,cid,'뭘 확인해?'))['content']
    await send(api,cid,'8시간',user=USER_B,expected=404)
    r=await send(api,cid,'일주일에 10시간 정도')
    assert '가용 시간 확인: 2026-12-28' in r['content'] and '600분' in r['content']
    card=ref(await send(api,cid,'6시간'),'goal_card')
    assert card['confirmable'] and card['goals'][0]['deadline']=='2027-02-28'
    assert card['goals'][0]['title']=='백준 골드 만들기'
    assert (await api.get('/goals',headers=auth(USER_A))).json()==[]
    await action(api,cid,'confirm_goal_draft',card['draft_id'])
    assert len((await api.get('/goals',headers=auth(USER_A))).json())==1
    for week,minutes in [('2026-12-14',480),('2026-12-21',600),('2026-12-28',360)]:
        load=(await api.get('/load',headers=auth(USER_A),params={'week_start':week})).json()
        assert load['available_minutes']==minutes


async def test_settings_availability_not_reasked_and_short_year(integrated):
    api,_=integrated
    cid,_=await setup(api)
    for week in ('2026-12-21','2026-12-28'):
        r=await api.put('/availability',headers=auth(USER_A),json={'week_start':week,'available_minutes':480,'source':'user'})
        assert r.status_code==200,r.text
    r=await collect(api,cid,'27년 2월 28일까지')
    card=ref(r,'goal_card')
    assert card['goals'][0]['deadline']=='2027-02-28' and card['confirmable']
    assert '가용 시간 확인:' not in r['content']


async def test_settings_changed_after_question_does_not_overwrite(integrated):
    api,_=integrated
    cid,_=await setup(api)
    await collect(api,cid,'겨울방학 끝나기 전까지')
    for week in ('2026-12-21','2026-12-28'):
        r=await api.put('/availability',headers=auth(USER_A),json={'week_start':week,'available_minutes':480,'source':'user'})
        assert r.status_code==200,r.text
    card=ref(await send(api,cid,'0분'),'goal_card')
    assert card['confirmable']
    assert (await api.get('/load',headers=auth(USER_A),params={'week_start':'2026-12-21'})).json()['available_minutes']==480


async def test_quick_buttons_weekly_narrative_memory_and_semester(integrated,monkeypatch):
    api,clock=integrated
    monkeypatch.setattr(review_service,'today_kst',lambda:clock[0])
    cid,sid=await setup(api)
    before=(await api.get('/rewards',headers=auth(USER_A))).json()
    assert '어떤 작업을 못 했나요' in (await send(api,cid,'못 했어'))['content']
    assert '가용 시간' in (await send(api,cid,'계획 조정해 줘'))['content']
    assert (await api.get('/rewards',headers=auth(USER_A))).json()==before
    r=await send(api,cid,'코딩은 20분씩 나눠서 추천해줘')
    assert r['ui_blocks'][0]['type']=='memory_panel'
    mem=(await api.get('/memories',headers=auth(USER_A))).json()
    assert len(mem)==1 and mem[0]['kind']=='stated'
    r=await send(api,cid,'이번 주 회고하기')
    stored=(await api.get('/reviews/weekly?week=2026-12-14',headers=auth(USER_A))).json()
    assert stored['narrative'] and stored['narrative'] in r['content']
    rewards=(await api.get('/rewards',headers=auth(USER_A))).json()
    assert '아직 학기가 시작하지 않았어요' in (await send(api,cid,'겨울방학 회고하기'))['content']
    clock[0]=date(2026,12,22)
    r=await send(api,cid,f'학기 #{sid} 회고하기')
    assert '목표 달성 확인 0/0개' in r['content'] and '작업 완료 0개' in r['content']
    assert (await api.get('/rewards',headers=auth(USER_A))).json()==rewards
    other=await send(api,None,f'학기 #{sid} 회고하기',user=USER_B)
    assert '겨울방학' not in other['content'] and '목표 달성 확인' not in other['content']
