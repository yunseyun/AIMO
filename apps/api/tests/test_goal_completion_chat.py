from datetime import timedelta
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from app.models import Goal, Semester, OnboardingFollowup, User
from app.schemas.goal import GoalCreate
from app.schemas.semester import SemesterCreate, SemesterUpdate
from app.services import goal_service, semester_service, conversation_service, user_service
from tests.test_onboarding_followup import enable, TODAY
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio


async def seed_active(session_factory, *, duplicate=False):
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        sem = await semester_service.create_semester(db, USER_A, SemesterCreate(name='기존 학기',
            start_date=TODAY-timedelta(days=30), end_date=TODAY+timedelta(days=90)))
        goal = await goal_service.create_goal(db, USER_A, GoalCreate(title='토익'))
        other = await goal_service.create_goal(db, USER_A, GoalCreate(title='토익' if duplicate else '논문'))
        return sem.id, goal.id, other.id


async def chat(api, message, cid=None, action=None, user=USER_A):
    body = {'message':message, 'conversation_id':cid}
    if action is not None:
        body['action'] = action
    return await api.post('/chat', headers=auth(user), json=body)


async def test_goal_completion_reward_followup_once(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, gid, other = await seed_active(session_factory)
    r = await chat(api, '토익 목표 달성했어')
    assert r.status_code == 200, r.text
    data = r.json()
    assert '도토리 30개' in data['content'] and '새로운 목표' in data['content']
    retry = await chat(api, f'목표 #{gid} 완료했어', data['conversation_id'])
    assert retry.status_code == 200, retry.text
    assert '중복' in retry.json()['content'] and '도토리 30개' not in retry.json()['content']
    async with session_factory() as db:
        assert (await db.get(Goal, gid)).status == 'done'
        assert (await db.get(Goal, other)).status == 'active'
        assert (await db.get(User, USER_A)).acorn_balance == 30
        rows = (await db.execute(select(OnboardingFollowup))).scalars().all()
        assert [(x.kind,x.target_id) for x in rows] == [('goal_completed',gid)]


async def test_ambiguous_and_other_user_no_write(api, session_factory, monkeypatch):
    enable(monkeypatch)
    _, gid, other = await seed_active(session_factory, duplicate=True)
    r = await chat(api, '토익 목표 완료했어')
    assert r.status_code == 200 and '아직 기록하지' in r.json()['content']
    r = await chat(api, f'목표 #{gid} 완료했어', user=USER_B)
    assert r.status_code == 200 and '아직 기록하지' in r.json()['content']
    async with session_factory() as db:
        assert (await db.get(Goal, gid)).status == 'active'
        assert (await db.get(Goal, other)).status == 'active'


async def test_goal_completion_rolls_back(api, session_factory, monkeypatch):
    enable(monkeypatch)
    _, gid, _ = await seed_active(session_factory)
    async def fail(*args, **kwargs):
        raise SQLAlchemyError('simulated')
    monkeypatch.setattr(conversation_service, '_save_followup_turn_locked', fail)
    r = await chat(api, f'목표 #{gid} 완료했어')
    assert r.status_code == 500
    async with session_factory() as db:
        assert (await db.get(Goal, gid)).status == 'active'
        assert (await db.get(User, USER_A)).acorn_balance == 0
        assert not (await db.execute(select(OnboardingFollowup))).scalars().all()


async def review(api):
    r = await chat(api, '학기 정보 수정')
    assert r.status_code == 200, r.text
    return r.json()['conversation_id'], r.json()['ui_blocks'][0]['ref']


def confirmation(draft):
    return {'type':'confirm_semester_draft','draft_id':draft}


async def test_reuse_same_semester(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, gid, _ = await seed_active(session_factory)
    cid, card = await review(api)
    assert card['mode'] == 'reuse' and card['semester_id'] == sid
    r = await chat(api, '확정', cid, confirmation(card['draft_id']))
    assert r.status_code == 200, r.text
    assert r.json()['ui_blocks'][0]['ref']['semester_id'] == sid
    assert (await chat(api, '확정', cid, confirmation(card['draft_id']))).json() == r.json()
    async with session_factory() as db:
        assert len((await db.execute(select(Semester))).scalars().all()) == 1
        assert (await db.get(Goal, gid)).semester_id == sid


async def test_revise_requires_new_confirmation(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, gid, _ = await seed_active(session_factory)
    cid, card = await review(api)
    r = await chat(api, '이름 수정', cid, {'type':'revise_semester_draft','draft_id':card['draft_id'], 'changes':{'name':'변경 학기'}})
    assert r.status_code == 200, r.text
    new = r.json()['ui_blocks'][0]['ref']
    assert new['mode'] == 'update' and new['draft_id'] != card['draft_id']
    async with session_factory() as db:
        assert (await db.get(Semester, sid)).name == '기존 학기'
    assert (await chat(api, '확정', cid, confirmation(card['draft_id']))).status_code == 409
    r = await chat(api, '확정', cid, confirmation(new['draft_id']))
    assert r.status_code == 200, r.text
    async with session_factory() as db:
        assert (await db.get(Semester, sid)).name == '변경 학기'
        assert (await db.get(Goal, gid)).semester_id == sid


async def test_stale_review_after_external_update(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, _, _ = await seed_active(session_factory)
    cid, card = await review(api)
    async with session_factory() as db:
        await semester_service.update_semester(db, USER_A, sid, SemesterUpdate(name='다른 변경'))
    assert (await chat(api, '확정', cid, confirmation(card['draft_id']))).status_code == 409
    assert (await chat(api, '확정', cid, confirmation(card['draft_id']), user=USER_B)).status_code == 404


async def test_revise_create_draft_without_writing(api, session_factory, monkeypatch):
    enable(monkeypatch)
    r = await chat(api, '학기 이름: 겨울방학')
    assert r.status_code == 200, r.text
    cid = r.json()['conversation_id']
    r = await chat(api, '시작일 2026-12-21', cid)
    assert r.status_code == 200, r.text
    r = await chat(api, '종료일 2027-02-28', cid)
    assert r.status_code == 200, r.text
    card = r.json()['ui_blocks'][0]['ref']
    r = await chat(api, '종료일 수정', cid, {'type':'revise_semester_draft',
        'draft_id':card['draft_id'], 'changes':{'end_date':'2027-02-25'}})
    assert r.status_code == 200, r.text
    new = r.json()['ui_blocks'][0]['ref']
    assert new['mode'] == 'create' and new['draft_id'] != card['draft_id']
    assert new['name'] == '겨울방학' and new['start_date'] == '2026-12-21'
    async with session_factory() as db:
        assert not (await db.execute(select(Semester))).scalars().all()
    assert (await chat(api, '확정', cid, confirmation(card['draft_id']))).status_code == 409
    r = await chat(api, '확정', cid, confirmation(new['draft_id']))
    assert r.status_code == 200, r.text
    async with session_factory() as db:
        sem = (await db.execute(select(Semester))).scalar_one()
        assert sem.end_date.isoformat() == '2027-02-25'


async def test_review_overlap_rejected_without_changes(api, session_factory, monkeypatch):
    enable(monkeypatch)
    sid, _, _ = await seed_active(session_factory)
    async with session_factory() as db:
        await semester_service.create_semester(db, USER_A, SemesterCreate(name='다음 학기',
            start_date=TODAY+timedelta(days=91), end_date=TODAY+timedelta(days=180)))
    cid, card = await review(api)
    r = await chat(api, '종료일 수정', cid, {'type':'revise_semester_draft','draft_id':card['draft_id'],
        'changes':{'end_date':(TODAY+timedelta(days=100)).isoformat()}})
    assert r.status_code == 200, r.text
    new = r.json()['ui_blocks'][0]['ref']
    r = await chat(api, '확정', cid, confirmation(new['draft_id']))
    assert r.status_code == 409, r.text
    async with session_factory() as db:
        assert (await db.get(Semester, sid)).end_date == TODAY+timedelta(days=90)
