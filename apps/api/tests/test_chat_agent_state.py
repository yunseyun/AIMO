"""대화별 상태 저장/복원 및 실제 채팅 API 실험 경로 테스트."""
from datetime import date
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.agents import chat_runtime
from app.agents.chat_state import ChatAgentState
from app.agents.goal_schemas import (
    GoalCandidate, GoalDraftResponse, GoalQuestionResponse, GoalSettingState,
)
from app.config import Settings, get_settings
from app.errors import ConflictError, NotFoundError
from app.main import app
from app.models import Message
from app.agents.schemas import ErrorResponse
from app.repositories import conversation_repository
from app.routers import chat as chat_router
from app.services import conversation_service, user_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio


async def test_state_version_and_ownership(session_factory):
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        await user_service.ensure_user(db, USER_B)
        msg = await conversation_service.save_chat_turn(
            db, USER_A, None, user_content="목표", assistant_content="질문",
            agent_state={"schema_version": 1}, expected_state_version=0,
        )
        cid = msg.conversation_id
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        assert snap.state_version == 1
        assert snap.agent_state == {"schema_version": 1}
        with pytest.raises(NotFoundError):
            await conversation_service.get_agent_state(db, USER_B, cid)
        with pytest.raises(NotFoundError):
            await conversation_service.save_chat_turn(
                db, USER_B, cid, user_content="x", assistant_content="y",
                agent_state={}, expected_state_version=1,
            )
        await conversation_service.save_chat_turn(
            db, USER_A, cid, user_content="답", assistant_content="초안",
            agent_state={"schema_version": 1, "example": "new"}, expected_state_version=1,
        )
        with pytest.raises(ConflictError):
            await conversation_service.save_chat_turn(
                db, USER_A, cid, user_content="오래된 답", assistant_content="오래된 초안",
                agent_state={}, expected_state_version=1,
            )
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        assert snap.state_version == 2
        assert snap.agent_state["example"] == "new"
        assert len(await conversation_service.list_messages(db, USER_A, cid)) == 4


async def test_state_and_messages_rollback(session_factory, monkeypatch):
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        msg = await conversation_service.save_chat_turn(
            db, USER_A, None, user_content="기존", assistant_content="답변",
            agent_state={"schema_version": 1}, expected_state_version=0,
        )
        cid = msg.conversation_id
    original_add = conversation_repository.add

    async def fail(db, obj):
        await original_add(db, obj)
        if isinstance(obj, Message) and obj.role == "assistant":
            raise SQLAlchemyError("forced")

    monkeypatch.setattr(conversation_repository, "add", fail)
    async with session_factory() as db:
        with pytest.raises(SQLAlchemyError):
            await conversation_service.save_chat_turn(
                db, USER_A, cid, user_content="새 질문", assistant_content="실패",
                agent_state={}, expected_state_version=1,
            )
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        assert snap.agent_state == {"schema_version": 1}
        assert snap.state_version == 1
        assert len(await conversation_service.list_messages(db, USER_A, cid)) == 2


async def test_goal_context_persists_across_chat_requests(api, session_factory, monkeypatch):
    settings = Settings(_env_file=None, supabase_url=TEST_SUPABASE_URL,
                        supabase_jwt_secret=TEST_JWT_SECRET, ai_mode="mock", enable_goal_chat=True)
    app.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr(chat_router, "today_kst", lambda: date(2026, 12, 14))
    initial = GoalSettingState(candidates=[GoalCandidate(
        candidate_id="candidate-1", title="토익 850점", completion_criteria="공식 시험 850점 이상",
    )])
    question = GoalQuestionResponse(content="언제까지?", state=initial,
                                    candidate_id="candidate-1", field="deadline")
    completed = GoalSettingState(candidates=[GoalCandidate(
        candidate_id="candidate-1", title="토익 850점", completion_criteria="공식 시험 850점 이상",
        deadline_status="specified", deadline=date(2027, 2, 28),
    )])
    draft = GoalDraftResponse.from_state(completed, content="목표 초안")
    goal = Mock(spec=["generate"])
    goal.generate.side_effect = ['{"route":"goal"}', question.model_dump_json(),
                                 '{"route":"goal"}', draft.model_dump_json()]
    planner = Mock(spec=["generate"])
    # 매 API 요청에서 새 agent를 만든다. 외부 LLM은 호출하지 않는다.
    def builder(**kwargs):
        return chat_runtime.build_goal_chat_agent(**kwargs, goal_llm=goal, planner_llm=planner)
    monkeypatch.setattr(chat_router, "build_goal_chat_agent", builder)
    first = await api.post("/chat", headers=auth(USER_A), json={"message": "토익 850점 받고 싶어"})
    assert first.status_code == 200, first.text
    cid = first.json()["conversation_id"]
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        assert ChatAgentState.from_storage(snap.agent_state).goal_context.previous_question.field == "deadline"
        assert snap.state_version == 1
    second = await api.post("/chat", headers=auth(USER_A), json={
        "conversation_id": cid, "message": "2027년 2월 28일까지",
    })
    assert second.status_code == 200, second.text
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        state = ChatAgentState.from_storage(snap.agent_state)
        assert state.goal_context.draft_presented
        assert state.goal_context.state.candidates[0].deadline == date(2027, 2, 28)
        assert snap.state_version == 2
        assert len(await conversation_service.list_messages(db, USER_A, cid)) == 4
    planner.generate.assert_not_called()


async def test_default_chat_preserves_legacy_state(api, session_factory):
    settings = Settings(_env_file=None, supabase_url=TEST_SUPABASE_URL,
                        supabase_jwt_secret=TEST_JWT_SECRET, ai_mode="mock")
    app.dependency_overrides[get_settings] = lambda: settings
    response = await api.post("/chat", headers=auth(USER_A), json={"message": "안녕"})
    assert response.status_code == 200, response.text
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, response.json()["conversation_id"])
        assert snap.agent_state == {}
        assert snap.state_version == 0


async def test_failed_ai_turn_does_not_change_saved_state(api, session_factory, monkeypatch):
    settings = Settings(_env_file=None, supabase_url=TEST_SUPABASE_URL,
                        supabase_jwt_secret=TEST_JWT_SECRET, ai_mode="mock", enable_goal_chat=True)
    app.dependency_overrides[get_settings] = lambda: settings
    stored = ChatAgentState().to_storage()
    async with session_factory() as db:
        await user_service.ensure_user(db, USER_A)
        msg = await conversation_service.save_chat_turn(
            db, USER_A, None, user_content="기존", assistant_content="답변",
            agent_state=stored, expected_state_version=0,
        )
        cid = msg.conversation_id
    monkeypatch.setattr(chat_router, "build_goal_chat_agent", lambda **kw: Mock())
    async def fail(*args, **kwargs):
        return ErrorResponse(code="LLM_REQUEST_ERROR", message="테스트 오류"), kwargs["context"]
    monkeypatch.setattr(chat_router, "run_goal_chat_turn", fail)
    response = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": "새 요청"})
    assert response.status_code == 502, response.text
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        assert snap.agent_state == stored
        assert snap.state_version == 1
        assert len(await conversation_service.list_messages(db, USER_A, cid)) == 2
