"""Learner DB/API 통합. 기존 B1 계약과 Planner/Adjuster의 실제 추천 입력을 확인한다."""
from datetime import date
import pytest
from sqlalchemy.exc import SQLAlchemyError
from app.config import Settings, get_settings
from app.main import app
from app.services import conversation_service, memory_service
from app.schemas.memory import MemoryCreate
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth
from tests.test_task_chat import send, seed
from tests.test_replan_chat import replan_api, card, proposal
from tests.test_goal_onboarding import prepare, confirm, send as goal_send

pytestmark = pytest.mark.anyio


def enable_memory():
    previous = app.dependency_overrides[get_settings]
    app.dependency_overrides[get_settings] = lambda: previous().model_copy(update={'enable_memory_chat': True})


@pytest.fixture
async def memory_api(api):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode='mock', enable_memory_chat=True)
    return api


async def memories(api, user=USER_A):
    r = await api.get('/memories', headers=auth(user))
    assert r.status_code == 200, r.text
    return r.json()


async def test_stated_consent_and_duplicate(memory_api):
    r = await send(memory_api, '난 저녁에 코딩이 더 잘돼')
    assert r.status_code == 200 and '아직 저장하지' in r.json()['content']
    assert await memories(memory_api) == []
    cid = r.json()['conversation_id']
    r = await send(memory_api, '기억해: 코딩은 저녁에 집중이 잘돼', cid)
    assert r.status_code == 200 and r.json()['ui_blocks'] == [{'type':'memory_panel','ref':{}}]
    rows = await memories(memory_api)
    assert len(rows) == 1 and rows[0]['kind'] == 'stated' and rows[0]['scope'] == '코딩 작업'
    messages = (await memory_api.get(f'/conversations/{cid}/messages', headers=auth(USER_A))).json()
    assert rows[0]['evidence'] == [{'message_id': messages[-2]['id']}]
    r = await send(memory_api, '기억해: 코딩은 저녁에 집중이 잘돼', cid)
    assert '중복 저장하지' in r.json()['content'] and len(await memories(memory_api)) == 1


async def test_manage_memory_and_isolation(memory_api):
    r = await send(memory_api, '코딩은 30분씩 나눠서 추천해줘')
    assert r.status_code == 200, r.text
    cid = r.json()['conversation_id']
    mid = (await memories(memory_api))[0]['id']
    assert (await send(memory_api, f'기억 #{mid} 삭제', user=USER_B)).status_code == 404
    assert (await send(memory_api, '기억 목록', cid, user=USER_B)).status_code == 404
    assert await memories(memory_api, USER_B) == []
    assert (await send(memory_api, f'기억 #{mid} 꺼줘', cid)).status_code == 200
    r = await send(memory_api, '코딩은 45분씩 나눠서 추천해줘', cid)
    assert '자동으로 덮어쓰거나' in r.json()['content']
    assert (await memories(memory_api))[0]['status'] == 'off'
    assert (await send(memory_api, f'기억 #{mid} 수정: 코딩은 45분씩 나눠서 추천해줘', cid)).status_code == 200
    assert (await memories(memory_api))[0]['status'] == 'off'
    assert (await send(memory_api, f'기억 #{mid} 켜줘', cid)).status_code == 200
    assert (await memories(memory_api))[0]['status'] == 'active'
    assert (await send(memory_api, f'기억 #{mid} 삭제', cid)).status_code == 200
    assert await memories(memory_api) == []
    assert (await send(memory_api, '기억 목록', cid)).status_code == 200
    assert await memories(memory_api) == []


async def test_forget_only_immediately_created_memory(memory_api):
    r = await send(memory_api, '코딩은 20분씩 나눠서 추천해줘')
    cid = r.json()['conversation_id']
    assert len(await memories(memory_api)) == 1
    r = await send(memory_api, '이건 기억하지 마', cid)
    assert r.status_code == 200 and '삭제했어요' in r.json()['content']
    assert await memories(memory_api) == []
    r = await send(memory_api, '이건 기억하지 마', cid)
    assert r.status_code == 200 and '새 기억을 저장하지' in r.json()['content']
    messages = (await memory_api.get(f'/conversations/{cid}/messages', headers=auth(USER_A))).json()
    assert any('20분' in m['content'] for m in messages)


async def test_edited_inference_requires_new_confirmation(memory_api, session_factory):
    await memories(memory_api)
    async with session_factory() as db:
        m = await memory_service.create_memory(db, USER_A, MemoryCreate(kind='inferred',
            content='코딩은 30분씩 나눠서 추천해줘', scope='코딩 작업', source='progress_pattern'))
    async with session_factory() as db:
        assert not await memory_service.list_usable_memories(db, USER_A)
    assert (await send(memory_api, f'기억 #{m.id} 확인')).status_code == 200
    async with session_factory() as db:
        assert len(await memory_service.list_usable_memories(db, USER_A)) == 1
    r = await memory_api.patch(f'/memories/{m.id}', headers=auth(USER_A), json={'content':'코딩은 45분씩 나눠서 추천해줘'})
    assert r.status_code == 200 and r.json()['last_confirmed_at'] is None
    async with session_factory() as db:
        assert not await memory_service.list_usable_memories(db, USER_A)


async def test_memory_and_message_rollback_together(memory_api, monkeypatch):
    original = conversation_service._add_message
    async def fail(db, conv, data):
        if data.role == 'assistant':
            raise SQLAlchemyError('test failure')
        return await original(db, conv, data)
    monkeypatch.setattr(conversation_service, '_add_message', fail)
    r = await send(memory_api, '코딩은 20분씩 나눠서 추천해줘')
    assert r.status_code == 500 and await memories(memory_api) == []
    assert (await memory_api.get('/conversations', headers=auth(USER_A))).json() == []


async def test_planner_regenerates_after_memory_change_and_delete(api, monkeypatch):
    cid, old = await prepare(api, monkeypatch)
    enable_memory()
    assert old['goals'][0]['tasks'][0]['est_minutes'] == 30
    r = await send(api, '작업은 20분씩 나눠서 추천해줘', cid)
    assert r.status_code == 200, r.text
    mid = (await memories(api))[0]['id']
    r = await api.post('/chat', headers=auth(USER_A), json=confirm(cid, old['draft_id']))
    assert r.status_code == 409, r.text
    new = (await goal_send(api, cid, '계획 다시 생성'))['ui_blocks'][0]['ref']
    assert new['goals'][0]['tasks'][0]['est_minutes'] == 20
    assert (await api.delete(f'/memories/{mid}', headers=auth(USER_A))).status_code == 204
    r = await api.post('/chat', headers=auth(USER_A), json=confirm(cid, new['draft_id']))
    assert r.status_code == 409, r.text
    refreshed = (await goal_send(api, cid, '계획 다시 생성'))['ui_blocks'][0]['ref']
    assert refreshed['goals'][0]['tasks'][0]['est_minutes'] == 30
    assert await memories(api) == []


async def test_adjuster_changes_selection_and_old_approval_is_blocked(replan_api):
    enable_memory()
    tasks = await seed(replan_api, USER_A, '코딩', '조사', minutes=120)
    first = await send(replan_api, '이번 주 가용 시간: 2시간')
    old = card(first)
    cid = first.json()['conversation_id']
    assert (await proposal(replan_api, old))['changes'][0]['task_id'] == tasks[0]['id']
    r = await send(replan_api, '코딩 작업은 재계획할 때 우선 유지해줘', cid)
    assert r.status_code == 200, r.text
    assert (await replan_api.post(f'/proposals/{old}/approve', headers=auth(USER_A))).status_code == 409
    second = card(await send(replan_api, '이번 주 계획 조정해줘', cid))
    assert (await proposal(replan_api, second))['changes'][0]['task_id'] == tasks[1]['id']
    mid = (await memories(replan_api))[0]['id']
    assert (await replan_api.patch(f'/memories/{mid}', headers=auth(USER_A),json={'status':'off'})).status_code == 200
    assert (await replan_api.post(f'/proposals/{second}/approve', headers=auth(USER_A))).status_code == 409
    third = card(await send(replan_api, '이번 주 계획 조정해줘', cid))
    assert (await proposal(replan_api, third))['changes'][0]['task_id'] == tasks[0]['id']


async def test_pattern_reads_owned_latest_events_without_creating_memory(replan_api, monkeypatch):
    enable_memory()
    monkeypatch.setattr(conversation_service, 'today_kst', lambda: date(2026,12,15))
    tasks = await seed(replan_api, USER_A, '코딩', '조사', '발표', minutes=120)
    for t in tasks[:2]:
        r = await send(replan_api, f"작업 #{t['id']} 절반 했어. 생각보다 오래 걸렸어")
        assert r.status_code == 200, r.text
    assert (await send(replan_api, f"작업 #{tasks[2]['id']} 절반 했어")).status_code == 200
    other = (await seed(replan_api, USER_B, '타인 작업'))[0]
    assert (await send(replan_api, f"작업 #{other['id']} 절반 했어. 생각보다 오래 걸렸어", user=USER_B)).status_code == 200
    r = await send(replan_api, '내가 어떤 패턴이 있어?')
    assert r.status_code == 200 and '3개 중 2개' in r.json()['content']
    assert await memories(replan_api) == []
