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


async def test_chat_progress_metadata_is_persisted_and_undo_targets_event(task_api, session_factory):
    t = (await seed(task_api, USER_A, '코딩'))[0]
    r = await send(task_api, '어제 코딩 절반 했어. 1시간 20분 걸렸어.')
    assert ids(r) == [t['id']]
    event_id = r.json()['ui_blocks'][0]['ref']['progress_event_id']
    async with session_factory() as db:
        e = await db.get(ProgressEvent, event_id)
        assert (e.status, e.percent, e.actual_minutes, e.performed_on) == ('partial', 50, 80, date(2026, 12, 14))
    duplicate = await send(task_api, '어제 코딩 절반 했어. 1시간 20분 걸렸어.', r.json()['conversation_id'])
    assert '중복 기록하지' in duplicate.json()['content']
    assert 'progress_event_id' not in duplicate.json()['ui_blocks'][0]['ref']
    undo = await task_api.post(f"/tasks/{t['id']}/progress/{event_id}/undo", headers=auth(USER_A), json={})
    assert undo.status_code == 201, undo.text
    assert undo.json()['task']['progress_percent'] == 0


async def test_incomplete_reason_and_qualitative_feedback_preserve_state(task_api, session_factory):
    t = (await seed(task_api, USER_A, '코딩'))[0]
    r = await send(task_api, '오늘은 피곤해서 코딩 못 했어')
    assert ids(r) == [t['id']]
    cid = r.json()['conversation_id']
    r2 = await send(task_api, '코딩 절반 했어', cid)
    r3 = await send(task_api, '생각보다 오래 걸렸어', cid)
    assert ids(r3) == [t['id']]
    assert '기존 상태와 진행률은 유지' in r3.json()['content']
    retry = await send(task_api, '생각보다 오래 걸렸어', cid)
    assert '중복 기록하지' in retry.json()['content']
    async with session_factory() as db:
        tdb = await db.get(Task, t['id'])
        assert (tdb.status, tdb.progress_percent, tdb.week_start) == ('partial', 50, date.fromisoformat(WEEK))
        events = (await db.execute(select(ProgressEvent).order_by(ProgressEvent.id))).scalars().all()
        assert len(events) == 3
        assert (events[0].status, events[0].reason, events[0].actual_minutes) == ('todo', '피곤해서', None)
        assert (events[-1].status, events[-1].percent, events[-1].note, events[-1].actual_minutes) == ('partial', 50, '생각보다 오래 걸렸어', None)
    assert (await task_api.get('/rewards', headers=auth(USER_A))).json()['acorns'] == 0


async def test_observation_never_reopens_completed_task_or_repeats_reward(task_api, session_factory):
    t = (await seed(task_api, USER_A, '코딩'))[0]
    first = await send(task_api, '코딩 완료했어')
    cid = first.json()['conversation_id']
    await send(task_api, '코딩 못 했어', cid)
    await send(task_api, '어제 코딩 생각보다 오래 걸렸어', cid)
    note = await send(task_api, '코딩 생각보다 오래 걸렸어', cid)
    assert ids(note) == [t['id']]
    async with session_factory() as db:
        task = await db.get(Task, t['id'])
        assert (task.status, task.progress_percent) == ('done', 100)
        assert len((await db.execute(select(ProgressEvent))).scalars().all()) == 2
    reward = (await task_api.get('/rewards', headers=auth(USER_A))).json()
    assert reward['acorns'] == 2 and len(reward['history']) == 1


async def test_unsupported_multi_report_and_uncertain_progress_do_not_write(task_api, session_factory):
    await seed(task_api, USER_A, '코딩', '발표')
    for text in ('코딩 끝냈어. 발표 끝냈어', '코딩 아직 안 끝났는데 거의 다 했어', '만약 코딩 완료했어'):
        r = await send(task_api, text)
        assert r.status_code == 200, r.text
        assert '아직 기록하지 않았어요' in r.json()['content']
    async with session_factory() as db:
        assert not (await db.execute(select(ProgressEvent))).scalars().all()


async def test_real_suggestion_requires_new_explicit_report(task_api, session_factory, monkeypatch):
    from app.agents.planner import BazePlannerLLM
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode='real', enable_task_chat=True)
    t = (await seed(task_api, USER_A, '코딩'))[0]
    calls = []
    def suggest(self, messages):
        calls.append(messages)
        return '{"report":"코딩 완료했어"}'
    monkeypatch.setattr(BazePlannerLLM, 'generate', suggest)
    first = await send(task_api, '코딩 작업 정리했어')
    assert first.status_code == 200, first.text
    assert '아직 기록하지 않았어요' in first.json()['content']
    assert '코딩 완료했어' in first.json()['content']
    async with session_factory() as db:
        assert not (await db.execute(select(ProgressEvent))).scalars().all()
    confirmed = await send(task_api, '코딩 완료했어', first.json()['conversation_id'])
    assert ids(confirmed) == [t['id']]
    assert len(calls) == 1
