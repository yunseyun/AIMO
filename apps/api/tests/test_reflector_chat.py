"""B2-08 integration: existing review snapshot, ownership, rewards, and failure safety."""
from datetime import date, datetime, UTC

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import update

from app.config import Settings, get_settings
from app.main import app
from app.models import Goal
from app.routers import chat as chat_router
from app.services import conversation_service, reflector_service, progress_service, review_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth
from tests.test_reviews_api import tasks, fixed_today, _rec, _create, WEEK, NEXT

pytestmark = pytest.mark.anyio
TODAY = date(2026,11,25)


def settings(**overrides):
    return Settings(_env_file=None, supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
                    **{'ai_mode':'mock','enable_review_chat':True,**overrides})


@pytest.fixture
async def review_api(api, tasks, monkeypatch):
    # Imported fixture seeds tasks under a fixed historical date. Chat and direct API agree.
    monkeypatch.setattr(chat_router, 'today_kst', lambda: TODAY)
    monkeypatch.setattr(reflector_service, 'today_kst', lambda: TODAY)
    app.dependency_overrides[get_settings] = lambda: settings()
    return api, tasks


async def send(api, text, cid=None, user=USER_A):
    return await api.post('/chat', headers=auth(user),json={'message':text,'conversation_id':cid})


async def read(api,week=WEEK,user=USER_A):
    return await api.get(f'/reviews/weekly?week={week}',headers=auth(user))


async def test_chat_review_grounded_and_reward_once(review_api):
    api, tasks=review_api
    r=await _rec(api,tasks['코딩'],{'status':'done','actual_minutes':75,'performed_on':'2026-11-24'})
    eid=r.json()['event_id']
    await _rec(api,tasks['조사'],{'status':'partial','percent':50,'reason':'팀플','note':'생각보다 오래 걸렸어','performed_on':'2026-11-25'})
    undone=(await _rec(api,tasks['정리'],{'status':'done','performed_on':'2026-11-25'})).json()['event_id']
    await api.post(f"/tasks/{tasks['정리']}/progress/{undone}/undo",headers=auth(USER_A),json={})
    before=(await api.get('/rewards',headers=auth(USER_A))).json()['acorns']
    r=await send(api,'이번 주 나 어땠어?')
    assert r.status_code==200,r.text
    data=r.json(); cid=data['conversation_id']; content=data['content']
    assert data['ui_blocks']==[{'type':'review_panel','ref':{'week_start':WEEK}}]
    for text in ('코딩','75분',f'기록 #{eid}','팀플','완료 1개','일부 진행 1개'):
        assert text in content
    stored=(await read(api)).json()
    assert stored['metrics']['completed_est_minutes']==120
    assert stored['metrics']['completed_task_count']==1
    assert stored['narrative'] in content
    assert tasks['정리'] not in [x['task_id'] for x in stored['references']]
    assert (await api.get('/rewards',headers=auth(USER_A))).json()['acorns']==before+3
    # Additional records must not mutate the frozen report.
    await _rec(api,tasks['발표'],{'status':'done','performed_on':'2026-11-25'})
    before=(await api.get('/rewards',headers=auth(USER_A))).json()['acorns']
    r=await _create(api)
    assert r.status_code==200 and r.json()==stored
    repeat=await send(api,'이번 주 회고하기',cid)
    assert repeat.status_code==200 and stored['narrative'] in repeat.json()['content']
    assert (await api.get('/rewards',headers=auth(USER_A))).json()['acorns']==before
    assert (await read(api)).json()==stored


async def test_previous_week_and_followup_ownership(review_api):
    api,tasks=review_api
    await _rec(api,tasks['코딩'],{'status':'done','performed_on':'2026-11-20'})
    r=await send(api,'지난주 회고해줘'); assert r.status_code==200,r.text
    data=r.json();cid=data['conversation_id'];week='2026-11-16'
    assert data['ui_blocks'][0]['ref']['week_start']==week
    r=await send(api,'회고 근거 알려줘',cid);assert r.status_code==200 and '집계 기준 참조' in r.json()['content']
    assert r.json()['ui_blocks'][0]['ref']['week_start']==week
    r=await send(api,'회고 기준 다음 주 뭐부터 할까?',cid);assert r.status_code==200 and '저장된 회고' in r.json()['content']
    r=await send(api,f'{week} 주 회고 근거 알려줘',user=USER_B)
    assert r.status_code==200 and not r.json()['ui_blocks'] and '코딩' not in r.json()['content']
    assert (await send(api,'회고 근거 알려줘',cid,user=USER_B)).status_code==404
    assert (await read(api,week,user=USER_B)).status_code==404


async def test_empty_and_invalid_week(review_api):
    api,_=review_api
    r=await send(api,'다음 주 회고하기');assert r.status_code==200 and not r.json()['ui_blocks']
    assert (await read(api,NEXT)).status_code==404
    assert (await _create(api,NEXT)).status_code==422
    r=await send(api,'지난주 회고하기');assert r.status_code==200 and '근거가 부족' in r.json()['content']
    assert '아무것도 하지 않았다는 뜻은 아니' in r.json()['content']
    assert (await read(api,'2026-11-16')).json()['references']==[]


async def test_legacy_review_enriched_without_new_records(review_api):
    api,tasks=review_api
    app.dependency_overrides[get_settings]=lambda:settings(enable_review_chat=False)
    await _rec(api,tasks['코딩'],{'status':'done','performed_on':'2026-11-25'})
    old=(await _create(api)).json();assert old['narrative'] is None
    await _rec(api,tasks['조사'],{'status':'done','performed_on':'2026-11-25'})
    app.dependency_overrides[get_settings]=lambda:settings()
    r=await _create(api);assert r.status_code==200,r.text
    new=r.json();assert new['metrics']==old['metrics'] and new['references']==old['references']
    assert '코딩' in new['narrative'] and '조사' not in new['narrative'] and '기존 회고' in new['narrative']


async def test_observation_and_goal_achievement(review_api,session_factory):
    api,tasks=review_api
    # A non-completion note does not become a skipped/completed task.
    async with session_factory() as db, db.begin():
        await progress_service.record_observation_locked(db,USER_A,tasks['코딩'],note=None,reason='수업',actual_minutes=None,performed_on=TODAY)
        await db.execute(update(Goal).where(Goal.user_id==USER_A).values(status='done',completed_at=datetime(2026,11,25,2,tzinfo=UTC)))
    r=await send(api,'이번 주 회고하기');assert r.status_code==200,r.text
    assert '달성 확인' in r.json()['content'] and '수업' in r.json()['content']
    stored=(await read(api)).json();assert stored['metrics']['completed_task_count']==0 and stored['references']==[]


async def test_memory_used_for_next_action_and_deleted_for_new_review(review_api,session_factory):
    api,tasks=review_api
    app.dependency_overrides[get_settings]=lambda:settings(enable_memory_chat=True)
    # New unassigned task with matching preference. Existing tasks are current-week, not next-week candidates.
    r=await api.post('/goals',headers=auth(USER_A),json={'title':'코딩 연습','tasks':[{'title':'코딩 테스트','est_minutes':60,'done_criteria':'실행'}]})
    assert r.status_code==201,r.text
    r=await send(api,'코딩은 20분씩 나눠서 추천해줘');assert r.status_code==200,r.text
    mid=(await api.get('/memories',headers=auth(USER_A))).json()[0]['id']
    r=await send(api,'이번 주 회고하기');assert r.status_code==200,r.text
    assert '20분 단위' in r.json()['content']
    assert (await api.delete(f'/memories/{mid}',headers=auth(USER_A))).status_code==204
    r=await send(api,'지난주 회고하기');assert r.status_code==200,r.text
    assert '20분 단위' not in r.json()['content']
    # Earlier report remains an explicitly historical snapshot.
    assert '20분 단위' in (await read(api)).json()['narrative']


async def test_review_and_chat_rollback(review_api,monkeypatch):
    api,_=review_api
    original=conversation_service._add_message
    async def fail(db,conv,data):
        if data.role=='assistant':
            raise SQLAlchemyError('test failure')
        return await original(db,conv,data)
    monkeypatch.setattr(conversation_service,'_add_message',fail)
    before=(await api.get('/rewards',headers=auth(USER_A))).json()['acorns']
    r=await send(api,'이번 주 회고하기');assert r.status_code==500,r.text
    assert (await read(api)).status_code==404
    assert (await api.get('/rewards',headers=auth(USER_A))).json()['acorns']==before


async def test_changed_evidence_during_generation_conflicts(review_api,monkeypatch):
    api,tasks=review_api
    original=reflector_service.generate
    async def changed(snapshot, settings):
        narrative=await original(snapshot,settings)
        await _rec(api,tasks['코딩'],{'status':'done','performed_on':'2026-11-25'})
        return narrative
    monkeypatch.setattr(reflector_service,'generate',changed)
    r=await send(api,'이번 주 회고하기');assert r.status_code==409,r.text
    assert (await read(api)).status_code==404


async def test_real_failure_uses_grounded_fallback(review_api,monkeypatch):
    from app.agents.llm_client import LLMError
    from app.agents.planner import BazePlannerLLM
    api,tasks=review_api
    await _rec(api,tasks['코딩'],{'status':'done','performed_on':'2026-11-25'})
    calls=[]
    def fail(self,messages):
        calls.append(1)
        raise LLMError('test model failure')
    monkeypatch.setattr(BazePlannerLLM,'generate',fail)
    app.dependency_overrides[get_settings]=lambda:settings(ai_mode='real')
    r=await _create(api);assert r.status_code==201,r.text
    assert '코딩' in r.json()['narrative'] and '완료 1개' in r.json()['narrative'] and calls==[1]
    r=await _create(api);assert r.status_code==200 and calls==[1]
