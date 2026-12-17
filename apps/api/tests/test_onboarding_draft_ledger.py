"""Independent ledger contract through existing chat API."""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from app.models import Conversation, Goal, OnboardingDraft, Semester
from app.services import onboarding_draft_service
from tests.conftest import USER_A, USER_B, auth
from tests.test_integrated_chat import integrated, create_semester_draft, collect_goal, set_availability, action, send, status, ref

pytestmark = pytest.mark.anyio


async def test_ledger_receipt_survives_legacy_cache_removal(integrated, session_factory):
    api, _ = integrated
    cid, did = await create_semester_draft(api)
    async with session_factory() as db:
        row = await db.get(OnboardingDraft, did)
        assert row.status == 'pending' and row.payload['name'] == '겨울방학'
        assert row.semester_id is None and row.decided_at is None
    first = await action(api, cid, 'confirm_semester_draft', did)
    async with session_factory() as db, db.begin():
        row = await db.get(OnboardingDraft, did)
        assert row.status == 'saved' and row.decided_at is not None
        assert row.result == {'semester_id':ref(first,'semester_card')['semester_id']}
        conv = await db.get(Conversation, cid)
        conv.agent_state = {**conv.agent_state, 'semester_confirmations':{}}
    assert (await status(api, cid, did))['status'] == 'saved'
    assert await action(api, cid, 'confirm_semester_draft', did) == first


async def test_tampered_cache_cannot_confirm(integrated, session_factory):
    api, _ = integrated
    cid, did = await create_semester_draft(api)
    async with session_factory() as db, db.begin():
        conv = await db.get(Conversation, cid)
        conv.agent_state = {**conv.agent_state, 'semester_collection':{**conv.agent_state['semester_collection'], 'name':'다른 이름'}}
    await action(api, cid, 'confirm_semester_draft', did, expected=409)
    async with session_factory() as db:
        assert (await db.get(OnboardingDraft, did)).payload['name'] == '겨울방학'
        assert not (await db.execute(select(Semester))).scalars().all()


async def test_new_semester_review_supersedes_goal_card(integrated, session_factory):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    sid = ref(await action(api, cid, 'confirm_semester_draft', sd), 'semester_card')['semester_id']
    await set_availability(api, cid)
    gd = (await collect_goal(api, cid))['draft_id']
    review = ref(await send(api, cid, '학기 정보 수정'), 'semester_card')['draft_id']
    assert (await status(api, cid, gd))['status'] == 'superseded'
    assert (await status(api, cid, review))['status'] == 'pending'
    await action(api, cid, 'confirm_goal_draft', gd, expected=409)
    async with session_factory() as db:
        old = await db.get(OnboardingDraft, gd)
        assert old.semester_id == sid and old.base_plan_version is not None
        assert old.payload['goals'][0]['title'] == '토익 850점'
        assert old.decided_at is not None
        assert (await db.get(OnboardingDraft, review)).base_semester_snapshot['name'] == '겨울방학'
        assert not (await db.execute(select(Goal))).scalars().all()


async def test_ledger_reject_and_delete_preserves_domain(integrated, session_factory):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    sid = ref(await action(api, cid, 'confirm_semester_draft', sd), 'semester_card')['semester_id']
    await set_availability(api, cid)
    gd = (await collect_goal(api, cid))['draft_id']
    await status(api, cid, gd, user=USER_B, expected=404)
    first = await action(api, cid, 'reject_onboarding_draft', gd)
    assert await action(api, cid, 'reject_onboarding_draft', gd) == first
    assert (await status(api, cid, gd))['status'] == 'rejected'
    assert (await api.delete(f'/conversations/{cid}',headers=auth(USER_A))).status_code == 204
    async with session_factory() as db:
        assert not (await db.execute(select(OnboardingDraft))).scalars().all()
        assert await db.get(Semester,sid) is not None


async def test_ledger_failure_rolls_back_goal_and_receipt(integrated, session_factory, monkeypatch):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    await action(api, cid, 'confirm_semester_draft', sd)
    await set_availability(api, cid)
    gd = (await collect_goal(api, cid))['draft_id']
    original = onboarding_draft_service.sync
    async def fail(*args, **kwargs):
        await original(*args, **kwargs)
        raise SQLAlchemyError('forced ledger rollback')
    monkeypatch.setattr(onboarding_draft_service, 'sync', fail)
    await action(api, cid, 'confirm_goal_draft', gd, expected=500)
    async with session_factory() as db:
        row = await db.get(OnboardingDraft, gd)
        assert row.status == 'pending' and row.result is None and row.decision_message_id is None
        assert not (await db.execute(select(Goal))).scalars().all()
