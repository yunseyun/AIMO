"""기존 제안 API와 채팅 연결: 실제 DB 및 승인 경계 검증."""
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.main import app
from app.models import ChangeProposal
from app.routers import chat as chat_router
from app.services import conversation_service, goal_service, semester_service, progress_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth
from tests.test_task_chat import seed, send

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 15)
WEEK = '2026-12-14'


@pytest.fixture
async def replan_api(api, monkeypatch):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode='mock', enable_task_chat=True, enable_replan_chat=True)
    for module in (chat_router, goal_service, semester_service, progress_service):
        monkeypatch.setattr(module, 'today_kst', lambda: TODAY)
    return api


async def set_time(api, minutes):
    r = await api.put('/availability', headers=auth(USER_A), json={
        'week_start': WEEK, 'available_minutes': minutes, 'source': 'user'})
    assert r.status_code == 200, r.text


async def load(api):
    r = await api.get('/load', headers=auth(USER_A), params={'week_start': WEEK})
    assert r.status_code == 200, r.text
    return r.json()


def card(r):
    assert r.status_code == 200, r.text
    blocks = r.json()['ui_blocks']
    assert len(blocks) == 1 and blocks[0]['type'] == 'replan_card', r.text
    return blocks[0]['ref']['proposal_id']


async def proposal(api, pid):
    r = await api.get(f'/proposals/{pid}', headers=auth(USER_A))
    assert r.status_code == 200, r.text
    return r.json()


async def test_availability_fact_survives_reject_and_preview_keeps_tasks(replan_api):
    tasks = await seed(replan_api, USER_A, '조사', '코딩', '발표', minutes=120)
    await set_time(replan_api, 480)
    r = await send(replan_api, '이번 주 팀플 때문에 4시간밖에 못 써')
    pid = card(r)
    p = await proposal(replan_api, pid)
    assert p['status'] == 'pending'
    assert p['impact']['current']['remaining_minutes'] == 360
    assert p['impact']['after_proposal']['remaining_minutes'] == 240
    assert (await load(replan_api))['available_minutes'] == 240
    for t in tasks:
        assert (await replan_api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json()['week_start'] == WEEK
    history = await replan_api.get(f"/conversations/{r.json()['conversation_id']}/messages", headers=auth(USER_A))
    assert history.json()[-1]['ui_blocks'] == r.json()['ui_blocks']
    assert (await replan_api.post(f'/proposals/{pid}/reject', headers=auth(USER_A))).status_code == 200
    assert (await load(replan_api))['remaining_minutes'] == 360
    assert (await load(replan_api))['available_minutes'] == 240


async def test_explicit_postpone_approve_and_revert(replan_api):
    task = (await seed(replan_api, USER_A, '코딩'))[0]
    await set_time(replan_api, 240)
    pid = card(await send(replan_api, '코딩 미뤄줘'))
    p = await proposal(replan_api, pid)
    assert p['changes'] == [{'task_id': task['id'], 'action': 'postpone'}]
    assert (await replan_api.post(f'/proposals/{pid}/approve', headers=auth(USER_A))).status_code == 200
    assert (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()['status'] == 'postponed'
    assert (await replan_api.post(f'/proposals/{pid}/revert', headers=auth(USER_A))).status_code == 200
    assert (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()['week_start'] == WEEK


async def test_estimate_only_changes_on_approval(replan_api):
    task = (await seed(replan_api, USER_A, '코딩'))[0]
    await set_time(replan_api, 240)
    pid = card(await send(replan_api, '코딩 예상 시간 90분으로 바꿔줘'))
    assert (await proposal(replan_api, pid))['changes'][0]['new_est_minutes'] == 90
    assert (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()['est_minutes'] == 60
    assert (await replan_api.post(f'/proposals/{pid}/approve', headers=auth(USER_A))).status_code == 200
    assert (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()['est_minutes'] == 90


async def test_stale_proposal_refresh_uses_new_load(replan_api):
    await seed(replan_api, USER_A, '조사', '코딩', '발표', minutes=120)
    await set_time(replan_api, 480)
    r = await send(replan_api, '이번 주 가용 시간: 4시간')
    pid = card(r)
    await set_time(replan_api, 120)
    assert (await replan_api.post(f'/proposals/{pid}/approve', headers=auth(USER_A))).status_code == 409
    fresh = card(await send(replan_api, '바뀐 계획으로 다시 조정해 줘', r.json()['conversation_id']))
    assert fresh != pid
    p = await proposal(replan_api, fresh)
    assert p['impact']['current']['available_minutes'] == 120
    assert p['impact']['after_proposal']['remaining_minutes'] == 120


async def test_half_and_buffer_do_not_guess_or_replan(replan_api):
    await seed(replan_api, USER_A, '코딩', minutes=210)
    await set_time(replan_api, 480)
    r = await send(replan_api, '이번 주 팀플 때문에 시간이 반으로 줄었어')
    assert r.status_code == 200 and not r.json()['ui_blocks'] and '240분' in r.json()['content']
    assert (await load(replan_api))['available_minutes'] == 480
    r = await send(replan_api, '이번 주 가용 시간: 4시간', r.json()['conversation_id'])
    assert r.status_code == 200 and not r.json()['ui_blocks'] and '여유 시간' in r.json()['content']
    assert (await load(replan_api))['remaining_minutes'] == 210


async def test_ownership_and_ambiguous_target(replan_api, session_factory):
    await seed(replan_api, USER_A, '코딩', '코딩')
    other = (await seed(replan_api, USER_B, '남의 작업'))[0]
    for msg in ('코딩 미뤄줘', f"작업 #{other['id']} 미뤄줘"):
        r = await send(replan_api, msg)
        assert r.status_code == 200
        assert all(b['type'] != 'replan_card' for b in r.json()['ui_blocks'])
    assert (await send(replan_api, '이번 주 가용 시간: 4시간', r.json()['conversation_id'], user=USER_B)).status_code == 404
    async with session_factory() as db:
        assert not (await db.execute(select(ChangeProposal))).scalars().all()


async def test_message_failure_rolls_back_fact_and_proposal(replan_api, session_factory, monkeypatch):
    await seed(replan_api, USER_A, '코딩', minutes=180)
    await set_time(replan_api, 480)
    old = conversation_service._add_message
    async def fail(db, conv, data):
        if data.role == 'assistant':
            raise SQLAlchemyError('test failure')
        return await old(db, conv, data)
    monkeypatch.setattr(conversation_service, '_add_message', fail)
    r = await send(replan_api, '이번 주 가용 시간: 2시간')
    assert r.status_code == 500, r.text
    assert (await load(replan_api))['available_minutes'] == 480
    async with session_factory() as db:
        assert not (await db.execute(select(ChangeProposal))).scalars().all()


async def test_compound_progress_then_availability_uses_latest_load(replan_api):
    tasks = await seed(replan_api, USER_A, '자료 조사', '발표', '코딩', minutes=120)
    await set_time(replan_api, 480)
    r = await send(replan_api, '자료 조사는 절반 했고 이번 주엔 4시간밖에 못 써')
    assert r.status_code == 200, r.text
    blocks = r.json()['ui_blocks']
    task_ref = next(b['ref'] for b in blocks if b['type'] == 'task_card')
    assert task_ref['task_id'] == tasks[0]['id'] and task_ref['progress_event_id'] > 0
    pid = next(b['ref']['proposal_id'] for b in blocks if b['type'] == 'replan_card')
    p = await proposal(replan_api, pid)
    assert p['impact']['current']['remaining_minutes'] == 300
    assert (await load(replan_api))['available_minutes'] == 240
    assert (await replan_api.post(f'/proposals/{pid}/reject', headers=auth(USER_A))).status_code == 200
    assert (await load(replan_api))['remaining_minutes'] == 300
    assert (await replan_api.get(f"/tasks/{tasks[0]['id']}", headers=auth(USER_A))).json()['progress_percent'] == 50
    for task in tasks:
        assert (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()['week_start'] == WEEK


async def test_compound_ambiguous_task_keeps_availability(replan_api):
    await seed(replan_api, USER_A, '자료 조사', '자료 조사')
    await set_time(replan_api, 480)
    r = await send(replan_api, '자료 조사는 절반 했고 이번 주엔 4시간밖에 못 써')
    assert r.status_code == 200, r.text
    assert '가용 시간도 아직 변경하지' in r.json()['content']
    assert (await load(replan_api))['available_minutes'] == 480


async def test_compound_message_error_rolls_back_both_facts(replan_api, session_factory, monkeypatch):
    from app.models import ProgressEvent, Task
    tasks = await seed(replan_api, USER_A, '자료 조사', '발표', '코딩', minutes=120)
    await set_time(replan_api, 480)
    original = conversation_service._add_message
    async def fail(db, conv, data):
        if data.role == 'assistant':
            raise SQLAlchemyError('test failure')
        return await original(db, conv, data)
    monkeypatch.setattr(conversation_service, '_add_message', fail)
    r = await send(replan_api, '자료 조사는 절반 했고 이번 주엔 4시간밖에 못 써')
    assert r.status_code == 500, r.text
    assert (await load(replan_api))['available_minutes'] == 480
    async with session_factory() as db:
        assert (await db.get(Task, tasks[0]['id'])).progress_percent == 0
        assert not (await db.execute(select(ProgressEvent))).scalars().all()
        assert not (await db.execute(select(ChangeProposal))).scalars().all()


async def test_relative_reduction_requires_absolute_confirmation(replan_api):
    await seed(replan_api, USER_A, '코딩', minutes=120)
    await set_time(replan_api, 480)
    r = await send(replan_api, '이번 주 시간이 2시간 줄었어')
    assert r.status_code == 200 and '360분' in r.json()['content'] and not r.json()['ui_blocks']
    assert (await load(replan_api))['available_minutes'] == 480
    confirmed = await send(replan_api, '이번 주 가용 시간: 6시간', r.json()['conversation_id'])
    assert confirmed.status_code == 200
    assert (await load(replan_api))['available_minutes'] == 360


async def test_assign_week_checks_confirmed_destination_and_approval(replan_api):
    t = (await seed(replan_api, USER_A, '코딩', minutes=120))[0]
    r = await send(replan_api, '코딩 다음 주로 옮겨줘')
    assert r.status_code == 200 and not r.json()['ui_blocks'] and '먼저 확정' in r.json()['content']
    cid = r.json()['conversation_id']
    assert (await send(replan_api, '다음 주 가용 시간: 1시간', cid)).status_code == 200
    r = await send(replan_api, '코딩 다음 주로 옮겨줘', cid)
    assert not r.json()['ui_blocks'] and '초과' in r.json()['content']
    assert (await send(replan_api, '다음 주 가용 시간: 3시간', cid)).status_code == 200
    r = await send(replan_api, '코딩 다음 주로 옮겨줘', cid)
    pid = card(r)
    p = await proposal(replan_api, pid)
    assert p['week_start'] == '2026-12-21'
    assert p['changes'] == [{'task_id': t['id'], 'action': 'assign_week', 'week_start': '2026-12-21'}]
    assert p['impact']['after_proposal']['remaining_minutes'] == 120
    assert (await replan_api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json()['week_start'] == WEEK
    approved = await send(replan_api, '그렇게 해줘', cid)
    assert approved.status_code == 200, approved.text
    assert (await proposal(replan_api, pid))['status'] == 'approved'
    assert (await replan_api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json()['week_start'] == '2026-12-21'
    retry = await send(replan_api, '그렇게 해줘', cid)
    assert retry.status_code == 200 and '중복 적용하지' in retry.json()['content']
    assert (await replan_api.post(f'/proposals/{pid}/revert', headers=auth(USER_A))).status_code == 200
    assert (await replan_api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json()['week_start'] == WEEK


async def test_natural_reject_and_stale_approval(replan_api):
    await seed(replan_api, USER_A, '코딩', '발표', minutes=120)
    r = await send(replan_api, '이번 주 가용 시간: 2시간')
    pid = card(r)
    cid = r.json()['conversation_id']
    rejected = await send(replan_api, '그대로 둘게', cid)
    assert rejected.status_code == 200, rejected.text
    assert (await proposal(replan_api, pid))['status'] == 'rejected'
    assert (await load(replan_api))['available_minutes'] == 120
    r = await send(replan_api, '이번 주 계획 조정해줘', cid)
    pid = card(r)
    await set_time(replan_api, 60)
    assert (await send(replan_api, '조정안 승인해줘', cid)).status_code == 409
    assert (await proposal(replan_api, pid))['status'] == 'pending'
    assert (await load(replan_api))['remaining_minutes'] == 240
    assert (await send(replan_api, '조정안 승인해줘', cid, user=USER_B)).status_code == 404


async def test_old_card_not_implicitly_approved_after_other_turn(replan_api):
    await seed(replan_api, USER_A, '코딩', minutes=120)
    r = await send(replan_api, '이번 주 가용 시간: 1시간')
    pid = card(r)
    cid = r.json()['conversation_id']
    assert (await send(replan_api, '이번 주 할 일 알려줘', cid)).status_code == 200
    r = await send(replan_api, '조정안 승인해줘', cid)
    assert r.status_code == 200 and not r.json()['ui_blocks']
    assert (await proposal(replan_api, pid))['status'] == 'pending'


async def test_natural_decision_message_failure_rolls_back(replan_api, monkeypatch):
    await seed(replan_api, USER_A, '코딩', minutes=120)
    r = await send(replan_api, '이번 주 가용 시간: 1시간')
    pid = card(r)
    original = conversation_service._add_message
    async def fail(db, conv, data):
        if data.role == 'assistant':
            raise SQLAlchemyError('test failure')
        return await original(db, conv, data)
    monkeypatch.setattr(conversation_service, '_add_message', fail)
    r2 = await send(replan_api, '그렇게 해줘', r.json()['conversation_id'])
    assert r2.status_code == 500
    assert (await proposal(replan_api, pid))['status'] == 'pending'
    assert (await load(replan_api))['remaining_minutes'] == 120


async def test_alternative_card_is_distinct_and_other_card_becomes_stale_after_approval(replan_api):
    await seed(replan_api, USER_A, '조사', '코딩', minutes=120)
    first = await send(replan_api, '이번 주 가용 시간: 2시간')
    original = card(first)
    second = await send(replan_api, '다른 조정안 보여줘', first.json()['conversation_id'])
    alternate = card(second)
    assert alternate != original
    assert (await proposal(replan_api, original))['changes'] != (await proposal(replan_api, alternate))['changes']
    assert (await load(replan_api))['remaining_minutes'] == 240
    assert (await replan_api.post(f'/proposals/{alternate}/approve', headers=auth(USER_A))).status_code == 200
    assert (await replan_api.post(f'/proposals/{original}/approve', headers=auth(USER_A))).status_code == 409
