"""학기 카드의 명시적 확정, 재시도 및 트랜잭션 검증."""
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.agents.chat_state import ChatAgentState
from app.config import Settings, get_settings
from app.main import app
from app.models import Message, Semester
from app.repositories import conversation_repository
from app.routers import chat as chat_router
from app.services import conversation_service, semester_service
from app.schemas.semester import SemesterCreate
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 14)


def enable(monkeypatch):
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, supabase_url=TEST_SUPABASE_URL,
        supabase_jwt_secret=TEST_JWT_SECRET, ai_mode="mock", enable_semester_onboarding=True,
    )
    for module in (chat_router, conversation_service, semester_service):
        monkeypatch.setattr(module, "today_kst", lambda: TODAY)


async def pending(api):
    start = await api.post("/chat/start", headers=auth(USER_A), json={"request_id": str(uuid4())})
    assert start.status_code == 200, start.text
    cid = start.json()["conversation_id"]
    for message in ("학기 이름: 겨울방학", "시작일 2026-12-21", "종료일 2027-02-28"):
        r = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": message})
        assert r.status_code == 200, r.text
    return cid, r.json()["ui_blocks"][0]["ref"]["draft_id"]


def confirm(cid, draft):
    return {"conversation_id": cid, "message": "이대로 확정할게", "action": {
        "type": "confirm_semester_draft", "draft_id": draft,
    }}


async def test_confirm_and_retry(api, session_factory, monkeypatch):
    enable(monkeypatch)
    cid, draft = await pending(api)
    body = confirm(cid, draft)
    first = await api.post("/chat", headers=auth(USER_A), json=body)
    assert first.status_code == 200, first.text
    card = first.json()["ui_blocks"][0]["ref"]
    assert card["status"] == "saved" and card["draft_id"] == draft
    assert "목표" in first.json()["content"]
    retry = await api.post("/chat", headers=auth(USER_A), json=body)
    assert retry.status_code == 200 and retry.json() == first.json()
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        state = ChatAgentState.from_storage(snap.agent_state)
        assert state.semester_collection is None
        assert state.semester_confirmations[draft] == first.json()["message_id"]
        messages = await conversation_service.list_messages(db, USER_A, cid)
        assert len(messages) == 9
        rows = (await db.execute(select(Semester))).scalars().all()
        assert len(rows) == 1 and rows[0].id == card["semester_id"]
        assert rows[0].start_date == date(2026, 12, 21)
        assert rows[0].end_date == date(2027, 2, 28)


async def test_natural_language_does_not_confirm(api, session_factory, monkeypatch):
    enable(monkeypatch)
    cid, draft = await pending(api)
    response = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": "이대로 확정할게"})
    assert response.status_code == 200, response.text
    assert response.json()["ui_blocks"][0]["ref"]["status"] == "pending"
    async with session_factory() as db:
        assert not (await db.execute(select(Semester))).scalars().all()


async def test_stale_draft_and_other_user_blocked(api, session_factory, monkeypatch):
    enable(monkeypatch)
    cid, draft = await pending(api)
    other = await api.post("/chat", headers=auth(USER_B), json=confirm(cid, draft))
    assert other.status_code == 404, other.text
    revision = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": "종료일 2027-02-27"})
    assert revision.status_code == 200, revision.text
    new = revision.json()["ui_blocks"][0]["ref"]["draft_id"]
    assert new != draft
    stale = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, draft))
    assert stale.status_code == 409, stale.text
    async with session_factory() as db:
        assert not (await db.execute(select(Semester))).scalars().all()
    valid = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, new))
    assert valid.status_code == 200, valid.text


async def test_revalidate_current_semester(api, session_factory, monkeypatch):
    enable(monkeypatch)
    cid, draft = await pending(api)
    async with session_factory() as db:
        await semester_service.create_semester(db, USER_A, SemesterCreate(
            name="다른 학기", start_date=date(2026, 12, 21), end_date=date(2027, 3, 1)))
    r = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, draft))
    assert r.status_code == 409, r.text
    async with session_factory() as db:
        rows = (await db.execute(select(Semester))).scalars().all()
        assert len(rows) == 1 and rows[0].name == "다른 학기"


async def test_confirm_rolls_back_if_message_fails(api, session_factory, monkeypatch):
    enable(monkeypatch)
    cid, draft = await pending(api)
    original = conversation_repository.add
    async def fail(db, obj):
        await original(db, obj)
        if isinstance(obj, Message) and obj.role == "assistant":
            raise SQLAlchemyError("forced test error")
    monkeypatch.setattr(conversation_repository, "add", fail)
    r = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, draft))
    assert r.status_code == 500, r.text
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        state = ChatAgentState.from_storage(snap.agent_state)
        assert state.semester_collection.draft_id == draft
        assert not state.semester_confirmations
        assert len(await conversation_service.list_messages(db, USER_A, cid)) == 7
        assert not (await db.execute(select(Semester))).scalars().all()


async def test_confirm_rejects_payload_override(api, session_factory, monkeypatch):
    enable(monkeypatch)
    cid, draft = await pending(api)
    body = confirm(cid, draft)
    body["action"]["name"] = "조작된 이름"
    r = await api.post("/chat", headers=auth(USER_A), json=body)
    assert r.status_code == 422, r.text
    async with session_factory() as db:
        assert not (await db.execute(select(Semester))).scalars().all()
