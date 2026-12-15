"""후속 질문 원장·학기 경계·기존 기록 보존. 외부 모델 호출 없음."""
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.main import app
from app.models import Goal, OnboardingFollowup, Semester
from app.routers import chat as chat_router
from app.schemas.goal import GoalCreate
from app.schemas.semester import SemesterCreate
from app.services import conversation_service, goal_service, semester_service, user_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 14)


def enable(monkeypatch):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET, ai_mode='mock',
        enable_semester_onboarding=True, enable_goal_chat=True, enable_onboarding_followup=True)
    for module in (chat_router, conversation_service, goal_service, semester_service):
        monkeypatch.setattr(module, 'today_kst', lambda: TODAY)


async def seed(session_factory, *, ended=False, next_semester=False):
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        end = TODAY - timedelta(days=1) if ended else TODAY + timedelta(days=90)
        sem = await semester_service.create_semester(db, USER_A, SemesterCreate(
            name='기존 학기', start_date=TODAY-timedelta(days=90), end_date=end))
        # 기존 학기가 아직 유효한 시점에 목표를 만든다.
        async with db.begin():
            done, _ = await goal_service._insert_goal_locked(db, USER_A, sem.id, GoalCreate(title='프로젝트'))
            active, _ = await goal_service._insert_goal_locked(db, USER_A, sem.id, GoalCreate(title='논문'))
        await goal_service.complete_goal(db, USER_A, done.id)
        if next_semester:
            await semester_service.create_semester(db, USER_A, SemesterCreate(name='다음 학기',
                start_date=TODAY+timedelta(days=1), end_date=TODAY+timedelta(days=120)))
        return sem.id, done.id, active.id


async def start(api, cid=None, request_id=None, user=USER_A):
    body = {'request_id': request_id or str(uuid4())}
    if cid is not None:
        body['conversation_id'] = cid
    return await api.post('/chat/start', headers=auth(user), json=body)


async def events(session_factory):
    async with session_factory() as db:
        return (await db.execute(select(OnboardingFollowup))).scalars().all()


async def test_completed_goal_reuses_semester_once(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, gid, active = await seed(session_factory)
    rid = str(uuid4())
    first = await start(api, request_id=rid)
    assert first.status_code == 200, first.text
    payload = first.json()
    assert '목표 달성' in payload['assistant_message']['content']
    assert '기존 학기' in payload['assistant_message']['content']
    assert (await start(api, request_id=rid)).json() == payload
    again = await start(api)
    assert again.status_code == 200 and again.json()['assistant_message'] is None
    rows = await events(session_factory)
    assert [(r.kind, r.target_id) for r in rows] == [('goal_completed', gid)]
    async with session_factory() as db:
        assert (await db.get(Goal, active)).status == 'active'
        assert (await db.get(Goal, gid)).semester_id == sid


async def test_ended_semester_collect_new_and_preserve_history(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, gid, active = await seed(session_factory, ended=True)
    first = await start(api)
    assert first.status_code == 200, first.text
    cid = first.json()['conversation_id']
    assert '종료' in first.json()['assistant_message']['content']
    assert '시작일' in first.json()['assistant_message']['content']
    assert (await start(api, cid)).json()['assistant_message'] is None
    for text in ('학기 이름: 겨울방학', '시작일 2026-12-21', '종료일 2027-02-28'):
        r = await api.post('/chat', headers=auth(USER_A), json={'conversation_id':cid,'message':text})
        assert r.status_code == 200, r.text
    draft = r.json()['ui_blocks'][0]['ref']['draft_id']
    r = await api.post('/chat', headers=auth(USER_A), json={'conversation_id':cid,'message':'확정',
        'action':{'type':'confirm_semester_draft','draft_id':draft}})
    assert r.status_code == 200, r.text
    assert r.json()['ui_blocks'][0]['ref']['semester_id'] != sid
    async with session_factory() as db:
        assert (await db.get(Semester, sid)).name == '기존 학기'
        assert (await db.get(Goal, gid)).status == 'done'
        assert (await db.get(Goal, active)).status == 'active'
    assert {r.kind for r in await events(session_factory)} == {'semester_ended','goal_completed'}


async def test_future_semester_already_exists(api, session_factory, monkeypatch):
    enable(monkeypatch)
    await seed(session_factory, ended=True, next_semester=True)
    r = await start(api)
    assert r.status_code == 200, r.text
    content = r.json()['assistant_message']['content']
    assert '다음 학기' in content and '시작일' not in content


async def test_ordinary_chat_delivers_followup(api, session_factory, monkeypatch):
    enable(monkeypatch)
    await seed(session_factory)
    r = await api.post('/chat', headers=auth(USER_A), json={'message':'안녕'})
    assert r.status_code == 200, r.text
    assert '목표 달성' in r.json()['content']
    cid = r.json()['conversation_id']
    r = await api.post('/chat', headers=auth(USER_A), json={'conversation_id':cid,'message':'안녕'})
    assert r.status_code == 200, r.text
    assert '목표 달성' not in r.json()['content']
    assert len(await events(session_factory)) == 1


async def test_delete_conversation_keeps_delivery_and_ownership(api, session_factory, monkeypatch):
    enable(monkeypatch)
    await seed(session_factory)
    r = await start(api)
    cid = r.json()['conversation_id']
    assert (await start(api, cid, user=USER_B)).status_code == 404
    assert (await api.delete(f'/conversations/{cid}', headers=auth(USER_A))).status_code == 204
    rows = await events(session_factory)
    assert len(rows) == 1 and rows[0].conversation_id is None
    assert (await start(api)).json()['assistant_message'] is None


async def test_end_date_is_inclusive(api, session_factory, monkeypatch):
    enable(monkeypatch)
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        await semester_service.create_semester(db, USER_A, SemesterCreate(name='마지막 날',
            start_date=TODAY-timedelta(days=30), end_date=TODAY))
    r = await start(api)
    assert r.status_code == 200 and r.json()['assistant_message'] is None
    assert not await events(session_factory)


async def test_followup_and_message_rollback(api, session_factory, monkeypatch):
    enable(monkeypatch)
    await seed(session_factory)
    from sqlalchemy.exc import SQLAlchemyError
    from app.repositories import onboarding_followup_repository
    original = onboarding_followup_repository.record

    async def fail_after_record(*args, **kwargs):
        await original(*args, **kwargs)
        raise SQLAlchemyError('simulated failure')

    monkeypatch.setattr(onboarding_followup_repository, 'record', fail_after_record)
    async with session_factory() as db:
        with pytest.raises(SQLAlchemyError):
            await conversation_service.start_onboarding_chat(db, USER_A, None,
                request_id=str(uuid4()), question=None, followup_enabled=True)
        assert not await conversation_service.list_conversations(db, USER_A)
    assert not await events(session_factory)
    monkeypatch.setattr(onboarding_followup_repository, 'record', original)
    assert (await start(api)).json()['assistant_message'] is not None
