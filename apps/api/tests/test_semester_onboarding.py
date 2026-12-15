from datetime import date
from uuid import uuid4

import pytest
from app.config import Settings, get_settings
from app.main import app
from app.agents.chat_state import ChatAgentState
from app.routers import chat as chat_router
from app.services import conversation_service, semester_service
from app.errors import NotFoundError
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio


def enable(monkeypatch):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, supabase_url=TEST_SUPABASE_URL,
        supabase_jwt_secret=TEST_JWT_SECRET, ai_mode="mock", enable_semester_onboarding=True)
    monkeypatch.setattr(chat_router, "today_kst", lambda: date(2026, 12, 14))


async def test_start_retry_and_collect_without_saving(api, session_factory, monkeypatch):
    enable(monkeypatch)
    data = {"request_id": str(uuid4())}
    first = await api.post("/chat/start", headers=auth(USER_A), json=data)
    assert first.status_code == 200, first.text
    cid = first.json()["conversation_id"]
    assert first.json()["assistant_message"] is not None
    retry = await api.post("/chat/start", headers=auth(USER_A), json=data)
    assert retry.json() == first.json()
    async with session_factory() as db:
        msgs = await conversation_service.list_messages(db, USER_A, cid)
        assert [m.role for m in msgs] == ["assistant"]
    for text in ["학기 이름: 겨울방학", "시작일 2026-12-21", "종료일 2027-02-28"]:
        result = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": text})
        assert result.status_code == 200, result.text
    assert result.json()["ui_blocks"][0]["ref"]["status"] == "pending"
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        assert ChatAgentState.from_storage(snap.agent_state).semester_collection.name == "겨울방학"
        with pytest.raises(NotFoundError):
            await semester_service.get_current_semester(db, USER_A)
    other = await api.post("/chat/start", headers=auth(USER_B), json={"conversation_id": cid, "request_id": str(uuid4())})
    assert other.status_code == 404


async def test_start_disabled_by_default(api):
    response = await api.post("/chat/start", headers=auth(USER_A), json={"request_id": str(uuid4())})
    assert response.status_code == 404


async def test_existing_semester_skips_initial_question(api, session_factory, monkeypatch):
    from datetime import timedelta
    from app.schemas.semester import SemesterCreate
    from app.services import user_service
    from app.utils.time import today_kst
    enable(monkeypatch)
    today = today_kst()
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        await semester_service.create_semester(db, USER_A, SemesterCreate(
            name="현재 학기", start_date=today, end_date=today + timedelta(days=90)))
    request = {"request_id": str(uuid4())}
    response = await api.post("/chat/start", headers=auth(USER_A), json=request)
    assert response.status_code == 200, response.text
    assert response.json()["assistant_message"] is None
    retry = await api.post("/chat/start", headers=auth(USER_A), json=request)
    assert retry.json() == response.json()
