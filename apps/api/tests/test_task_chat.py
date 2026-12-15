"""실제 서비스와 테스트 SQLite DB를 사용한다. 외부 LLM 호출은 하지 않는다."""
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.main import app
from app.models import ProgressEvent, Task
from app.routers import chat as chat_router
from app.services import conversation_service, goal_service, semester_service, progress_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 15)
WEEK = '2026-12-14'


@pytest.fixture
async def task_api(api, monkeypatch):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode='mock', enable_task_chat=True)
    for module in (chat_router, goal_service, semester_service, progress_service):
        monkeypatch.setattr(module, 'today_kst', lambda: TODAY)
    return api


async def seed(api, user, *titles, minutes=60):
    r = await api.post('/semesters', headers=auth(user), json={
        'name': '테스트 학기', 'start_date': '2026-09-01', 'end_date': '2026-12-31'})
    assert r.status_code == 201, r.text
    r = await api.post('/goals', headers=auth(user), json={'title': '테스트 목표', 'tasks': [
        {'title': title, 'est_minutes': minutes, 'done_criteria': '작업 완료', 'week_start': WEEK} for title in titles]})
    assert r.status_code == 201, r.text
    r = await api.get('/tasks', headers=auth(user), params={'week_start': WEEK})
    assert r.status_code == 200, r.text
    return r.json()


async def send(api, message, cid=None, user=USER_A):
    return await api.post('/chat', headers=auth(user), json={'conversation_id': cid, 'message': message})


def ids(response):
    assert response.status_code == 200, response.text
    return [b['ref']['task_id'] for b in response.json()['ui_blocks'] if b['type'] == 'task_card']


async def test_week_cards_and_history(task_api):
    tasks = await seed(task_api, USER_A, '논문 읽기', '코딩')
    await seed(task_api, USER_B, '다른 사람 작업')
    r = await send(task_api, '이번 주 할 일 알려줘')
    assert ids(r) == [t['id'] for t in tasks]
    assert '다른 사람 작업' not in r.json()['content']
    cid = r.json()['conversation_id']
    history = await task_api.get(f'/conversations/{cid}/messages', headers=auth(USER_A))
    assert history.status_code == 200, history.text
    assert history.json()[-1]['ui_blocks'] == r.json()['ui_blocks']


async def test_progress_by_exact_title_and_single_card_reference(task_api, session_factory):
    t = (await seed(task_api, USER_A, '논문 읽기'))[0]
    r = await send(task_api, '논문 읽기를 절반 했어')
    assert ids(r) == [t['id']]
    assert '50%' in r.json()['content']
    cid = r.json()['conversation_id']
    r = await send(task_api, '이 작업 끝냈어', cid)
    assert ids(r) == [t['id']]
    assert '완료' in r.json()['content']
    async with session_factory() as db:
        task = await db.get(Task, t['id'])
        assert (task.status, task.progress_percent) == ('done', 100)
        events = (await db.execute(select(ProgressEvent).where(ProgressEvent.task_id == task.id))).scalars().all()
        assert len(events) == 2 and all(e.actual_minutes is None and e.reason is None for e in events)


async def test_ambiguous_and_duplicate_titles_never_choose(task_api, session_factory):
    tasks = await seed(task_api, USER_A, '논문 읽기', '논문 읽기')
    first = await send(task_api, '이번 주 할 일 알려줘')
    for text in ('이거 끝냈어', '논문 읽기 끝냈어'):
        r = await send(task_api, text, first.json()['conversation_id'])
        assert ids(r) == [t['id'] for t in tasks]
        assert '정확히 확인' in r.json()['content']
    async with session_factory() as db:
        assert not (await db.execute(select(ProgressEvent))).scalars().all()


async def test_duplicate_reports_and_reward_not_duplicated(task_api, session_factory):
    t = (await seed(task_api, USER_A, '코딩'))[0]
    r = await send(task_api, f"작업 #{t['id']} 완료했어")
    assert ids(r) == [t['id']]
    retry = await send(task_api, f"작업 #{t['id']} 완료했어", r.json()['conversation_id'])
    assert '중복 기록하지' in retry.json()['content']
    async with session_factory() as db:
        assert len((await db.execute(select(ProgressEvent))).scalars().all()) == 1
    rewards = await task_api.get('/rewards', headers=auth(USER_A))
    assert rewards.status_code == 200 and rewards.json()['acorns'] == 2


async def test_other_user_and_postpone_and_uncertain_progress_blocked(task_api, session_factory):
    mine = (await seed(task_api, USER_A, '내 작업'))[0]
    other = (await seed(task_api, USER_B, '다른 사람 작업'))[0]
    r = await send(task_api, f"작업 #{other['id']} 완료했어")
    assert other['id'] not in ids(r)
    for text in ('내 작업 미뤄줘', '내 작업 거의 다 했어'):
        r = await send(task_api, text)
        assert ids(r) == [mine['id']]
    async with session_factory() as db:
        assert not (await db.execute(select(ProgressEvent))).scalars().all()
        assert (await db.get(Task, mine['id'])).week_start == date.fromisoformat(WEEK)


async def test_message_failure_rolls_back_progress_and_reward(task_api, session_factory, monkeypatch):
    t = (await seed(task_api, USER_A, '코딩'))[0]
    old = conversation_service._add_message
    async def fail(db, conv, data):
        if data.role == 'assistant':
            raise SQLAlchemyError('test failure')
        return await old(db, conv, data)
    monkeypatch.setattr(conversation_service, '_add_message', fail)
    r = await send(task_api, f"작업 #{t['id']} 완료했어")
    assert r.status_code == 500, r.text
    async with session_factory() as db:
        assert (await db.get(Task, t['id'])).status == 'todo'
        assert not (await db.execute(select(ProgressEvent))).scalars().all()
    rewards = await task_api.get('/rewards', headers=auth(USER_A))
    assert rewards.status_code == 200 and rewards.json()['acorns'] == 0


async def test_skip_preserves_percent_and_does_not_grant_reward(task_api, session_factory):
    t = (await seed(task_api, USER_A, '코딩'))[0]
    first = await send(task_api, f"작업 #{t['id']} 70% 했어")
    assert ids(first) == [t['id']]
    r = await send(task_api, f"작업 #{t['id']} 건너뛸래", first.json()['conversation_id'])
    assert ids(r) == [t['id']]
    async with session_factory() as db:
        task = await db.get(Task, t['id'])
        assert (task.status, task.progress_percent) == ('skipped', 70)
    rewards = await task_api.get('/rewards', headers=auth(USER_A))
    assert rewards.status_code == 200 and rewards.json()['acorns'] == 0


async def test_chat_reward_receipt_matches_progress_event(task_api):
    task = (await seed(task_api, USER_A, '논문 읽기'))[0]
    response = await send(task_api, '논문 읽기 완료했어')
    assert ids(response) == [task['id']]
    assert '이번 완료로 도토리 2개를 받았어요.' in response.json()['content']
    events = (await task_api.get(f"/tasks/{task['id']}/progress", headers=auth(USER_A))).json()
    reward = (await task_api.get('/rewards', headers=auth(USER_A))).json()
    assert len(reward['history']) == 1
    assert reward['history'][0]['cause_event_id'] == events[-1]['id']
    assert reward['history'][0]['acorn_delta'] == 2
    retry = await send(task_api, '논문 읽기 완료했어', response.json()['conversation_id'])
    assert '도토리' not in retry.json()['content']
    assert (await task_api.get('/rewards', headers=auth(USER_A))).json() == reward


async def test_chat_reward_carry_without_new_acorn(task_api):
    task = (await seed(task_api, USER_A, '단어 암기', minutes=10))[0]
    partial = await send(task_api, '단어 암기 절반 했어')
    assert '도토리' not in partial.json()['content']
    done = await send(task_api, '단어 암기 완료했어', partial.json()['conversation_id'])
    assert ids(done) == [task['id']]
    assert '보상 시간 10분이 누적' in done.json()['content']
    reward = (await task_api.get('/rewards', headers=auth(USER_A))).json()
    assert (reward['acorns'], reward['carry_minutes']) == (0, 10)
    assert reward['history'][0]['acorn_delta'] == 0


async def test_chat_reward_undo_and_redone_uses_new_event(task_api):
    task = (await seed(task_api, USER_A, '코딩'))[0]
    first = await send(task_api, '코딩 완료했어')
    assert ids(first) == [task['id']]
    first_reward = (await task_api.get('/rewards', headers=auth(USER_A))).json()['history'][0]
    undone = await task_api.post(f"/tasks/{task['id']}/progress/{first_reward['cause_event_id']}/undo",
                                 json={}, headers=auth(USER_A))
    assert undone.status_code == 201, undone.text
    reward = (await task_api.get('/rewards', headers=auth(USER_A))).json()
    assert reward['acorns'] == 0
    assert reward['history'][0]['cause_event_id'] == undone.json()['event_id']
    assert reward['history'][0]['acorn_delta'] == -2
    again = await send(task_api, '코딩 완료했어', first.json()['conversation_id'])
    assert '이번 완료로 도토리 2개를 받았어요.' in again.json()['content']
    reward = (await task_api.get('/rewards', headers=auth(USER_A))).json()
    assert reward['acorns'] == 2
    assert len({h['cause_event_id'] for h in reward['history']}) == 3
