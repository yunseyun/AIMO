"""목표 카드/명시적 확정 및 실제 저장의 통합 검증. 외부 LLM 미사용."""
from datetime import date
from uuid import uuid4
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from app.config import Settings, get_settings
from app.main import app
from app.models import Goal, Milestone, Task, Message, OnboardingDraft
from app.routers import chat as chat_router
from app.repositories import conversation_repository
from app.services import conversation_service, semester_service, goal_service, goal_onboarding_service
from app.schemas.semester import SemesterCreate
from app.schemas.goal import GoalCreate
from app.schemas.conversation import UiBlock
from app.schemas.goal_onboarding import GoalOnboardingDraft
from app.agents.chat_state import ChatAgentState
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 14)


def enable(monkeypatch):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode="mock", enable_goal_chat=True, enable_semester_onboarding=True)
    for module in (chat_router, conversation_service, semester_service, goal_service):
        monkeypatch.setattr(module, "today_kst", lambda: TODAY)


async def send(api, cid, message):
    r = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": message})
    assert r.status_code == 200, r.text
    return r.json()


async def prepare(api, monkeypatch, *, availability=True):
    enable(monkeypatch)
    start = await api.post("/chat/start", headers=auth(USER_A), json={"request_id": str(uuid4())})
    assert start.status_code == 200, start.text
    cid = start.json()["conversation_id"]
    for text in ("학기 이름: 겨울방학", "시작일 2026-12-21", "종료일 2027-02-28"):
        r = await send(api, cid, text)
    semester = r["ui_blocks"][0]["ref"]["draft_id"]
    r = await api.post("/chat", headers=auth(USER_A), json={"conversation_id": cid, "message": "확정",
        "action": {"type": "confirm_semester_draft", "draft_id": semester}})
    assert r.status_code == 200, r.text
    if availability:
        for text in ("2026-12-21 가용 시간: 480분", "2026-12-28 가용 시간: 480분"):
            r = await send(api, cid, text)
            assert "480분" in r["content"]
    for text in ("목표: 토익 850점", "완료 기준: 공식 성적표 850점 이상", "기한: 미정"):
        r = await send(api, cid, text)
    card = r["ui_blocks"][0]["ref"]
    assert r["ui_blocks"][0]["type"] == "goal_card" and card["status"] == "pending"
    assert card["goals"][0]["deadline"] is None
    return cid, card


def confirm(cid, draft):
    return {"conversation_id": cid, "message": "이대로 확정할게", "action": {
        "type": "confirm_goal_draft", "draft_id": draft}}


async def test_full_mock_onboarding_save_and_retry(api, session_factory, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    assert card["confirmable"] and card["goals"][0]["tasks"][0]["week_start"] == "2026-12-21"
    async with session_factory() as db:
        assert not (await db.execute(select(Goal))).scalars().all()
    await send(api, cid, "이대로 확정할게")  # 자연어만으로 저장하지 않는다.
    async with session_factory() as db:
        assert not (await db.execute(select(Goal))).scalars().all()
    body = confirm(cid, card["draft_id"])
    first = await api.post("/chat", headers=auth(USER_A), json=body)
    assert first.status_code == 200, first.text
    assert [b["type"] for b in first.json()["ui_blocks"]] == ["goal_card", "roadmap", "task_card"]
    retry = await api.post("/chat", headers=auth(USER_A), json=body)
    assert retry.json() == first.json()
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        state = ChatAgentState.from_storage(snap.agent_state)
        assert state.goal_draft is None and not state.goal_context.state.candidates
        assert state.goal_confirmations[card["draft_id"]] == first.json()["message_id"]
        assert len((await db.execute(select(Goal))).scalars().all()) == 1
        assert len((await db.execute(select(Milestone))).scalars().all()) == 1
        assert len((await db.execute(select(Task))).scalars().all()) == 1


async def test_unconfirmed_availability_blocks_save(api, session_factory, monkeypatch):
    cid, card = await prepare(api, monkeypatch, availability=False)
    assert not card["confirmable"] and card["confirmation_requirements"]
    response = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, card["draft_id"]))
    assert response.status_code == 409, response.text
    async with session_factory() as db:
        assert not (await db.execute(select(Goal))).scalars().all()


async def test_other_user_and_changed_load_blocked(api, session_factory, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    response = await api.post("/chat", headers=auth(USER_B), json=confirm(cid, card["draft_id"]))
    assert response.status_code == 404, response.text
    # 기존 API에서 변경하면 대화 초안은 남아 있어도 확정 시 재검증한다.
    response = await api.put("/availability", headers=auth(USER_A), json={
        "week_start":"2026-12-21", "available_minutes":0, "source":"user"})
    assert response.status_code == 200, response.text
    response = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, card["draft_id"]))
    assert response.status_code == 409, response.text
    async with session_factory() as db:
        assert not (await db.execute(select(Goal))).scalars().all()


async def test_revision_invalidates_card(api, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    r = await send(api, cid, "목표: 토익 900점")
    new = r["ui_blocks"][0]["ref"]
    assert new["draft_id"] != card["draft_id"]
    assert new["goals"][0]["title"] == "토익 900점"
    r = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, card["draft_id"]))
    assert r.status_code == 409, r.text


async def with_second_goal(session_factory, cid, card):
    # Mock supports one goal. Simulate a newly presented, validated server draft
    # containing two goals, not a mutation of a previously presented draft ID.
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        state = ChatAgentState.from_storage(snap.agent_state)
        old = state.goal_draft
        assert old.draft_id == card["draft_id"]
        second = GoalCreate.model_validate({**old.goals[0].model_dump(), "title": "두 번째 목표"})
        draft = GoalOnboardingDraft.model_validate({**old.model_dump(),
            "draft_id": f"d-{uuid4().hex}", "goals": [*old.goals, second]})
        weekly, reasons = goal_onboarding_service.assess(draft)
        assert not reasons, reasons
        block = UiBlock(type="goal_card", ref={**card, "draft_id": draft.draft_id,
            "goals": [g.model_dump(mode="json") for g in draft.goals],
            "weekly_load": weekly, "confirmable": not reasons, "confirmation_requirements": reasons,
            "priorities": [*card["priorities"], None]})
        state = state.model_copy(update={"goal_draft": draft})
        await conversation_service.save_chat_turn(db, USER_A, cid, user_content="두 목표", assistant_content="검증된 초안",
            assistant_ui_blocks=[block], agent_state=state.to_storage(), expected_state_version=snap.state_version)
        async with db.begin():
            previous = await db.get(OnboardingDraft, old.draft_id)
            current = await db.get(OnboardingDraft, draft.draft_id)
            assert previous.status == "superseded" and len(previous.payload["goals"]) == 1
            assert current.status == "pending" and current.payload == draft.model_dump(mode="json")
        return draft.draft_id


async def test_multi_goal_atomic_success(api, session_factory, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    did = await with_second_goal(session_factory, cid, card)
    stale = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, card["draft_id"]))
    assert stale.status_code == 409, stale.text
    r = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, did))
    assert r.status_code == 200, r.text
    ids = r.json()["ui_blocks"][0]["ref"]["goal_ids"]
    assert len(ids) == 2
    async with session_factory() as db:
        for model in (Goal, Milestone, Task):
            assert len((await db.execute(select(model))).scalars().all()) == 2
        row = await db.get(OnboardingDraft, did)
        assert row.status == "saved" and row.result == {"goal_ids": ids}
        assert row.decision_message_id == r.json()["message_id"]


async def test_second_goal_failure_rolls_back_all(api, session_factory, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    did = await with_second_goal(session_factory, cid, card)
    original = goal_service._insert_goal_locked
    async def fail(db, user_id, semester_id, data):
        result = await original(db, user_id, semester_id, data)
        if data.title == "두 번째 목표":
            raise SQLAlchemyError("forced test error")
        return result
    monkeypatch.setattr(goal_service, "_insert_goal_locked", fail)
    r = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, did))
    assert r.status_code == 500, r.text
    async with session_factory() as db:
        snap = await conversation_service.get_agent_state(db, USER_A, cid)
        state = ChatAgentState.from_storage(snap.agent_state)
        assert state.goal_draft.draft_id == did and not state.goal_confirmations
        for model in (Goal, Milestone, Task):
            assert not (await db.execute(select(model))).scalars().all()
        row = await db.get(OnboardingDraft, did)
        assert row.status == "pending" and row.result is None and row.decision_message_id is None
        assert (await db.get(OnboardingDraft, card["draft_id"])).status == "superseded"


async def test_explicit_revision_disables_previous_card(api, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    body = confirm(cid, card["draft_id"])
    body["action"]["type"] = "revise_goal_draft"
    r = await api.post("/chat", headers=auth(USER_A), json=body)
    assert r.status_code == 200, r.text
    r = await api.post("/chat", headers=auth(USER_A), json=confirm(cid, card["draft_id"]))
    assert r.status_code == 409, r.text
    r = await send(api, cid, "목표: 토익 900점")
    assert r["ui_blocks"][0]["ref"]["draft_id"] != card["draft_id"]


async def test_coach_answers_survive_automatic_planner_failure(api, session_factory, monkeypatch):
    from app.agents.planner import PlannerService
    from app.agents.schemas import ErrorResponse

    enable(monkeypatch)
    start = await api.post('/chat/start', headers=auth(USER_A), json={'request_id': str(uuid4())})
    assert start.status_code == 200, start.text
    cid = start.json()['conversation_id']
    for text in ('학기 이름: 겨울방학', '시작일 2026-12-21', '종료일 2027-02-28'):
        r = await send(api, cid, text)
    r = await api.post('/chat', headers=auth(USER_A), json={
        'conversation_id': cid, 'message': '확정', 'action': {
            'type': 'confirm_semester_draft', 'draft_id': r['ui_blocks'][0]['ref']['draft_id'],
        },
    })
    assert r.status_code == 200, r.text
    for text in ('2026-12-21 가용 시간: 480분', '2026-12-28 가용 시간: 480분',
                 '목표: 토익 850점', '완료 기준: 공식 성적표 850점 이상'):
        await send(api, cid, text)
    with monkeypatch.context() as patch:
        patch.setattr(PlannerService, 'run_with_adjustment', lambda *a, **kw: ErrorResponse(
            code='LLM_REQUEST_ERROR', message='test planner failure'))
        failed = await send(api, cid, '기한: 미정')
    assert '계획 생성에 실패' in failed['content']
    assert failed['ui_blocks'] == []
    async with session_factory() as db:
        state = ChatAgentState.from_storage((await conversation_service.get_agent_state(db, USER_A, cid)).agent_state)
        candidate = state.goal_context.state.candidates[0]
        assert candidate.title == '토익 850점'
        assert candidate.deadline_status == 'undecided'
        assert state.goal_draft is None and state.goal_context.pending_plan is None
        assert not (await db.execute(select(Goal))).scalars().all()
    regenerated = await send(api, cid, '계획 다시 생성')
    card = regenerated['ui_blocks'][0]['ref']
    assert card['confirmable'] and card['goals'][0]['deadline'] is None
    r = await api.post('/chat', headers=auth(USER_A), json=confirm(cid, card['draft_id']))
    assert r.status_code == 200, r.text
    async with session_factory() as db:
        assert len((await db.execute(select(Goal))).scalars().all()) == 1


async def test_changed_plan_version_does_not_reissue_old_card_on_text_approval(api, session_factory, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    # Outside the two planning weeks: only the global plan version changes.
    r = await api.put('/availability', headers=auth(USER_A), json={
        'week_start': '2027-01-11', 'available_minutes': 240, 'source': 'user',
    })
    assert r.status_code == 200, r.text
    response = await send(api, cid, '이대로 확정할게')
    assert response['ui_blocks'] == []
    assert '계획 다시 생성' in response['content']
    async with session_factory() as db:
        state = ChatAgentState.from_storage((await conversation_service.get_agent_state(db, USER_A, cid)).agent_state)
        assert state.goal_draft is None and state.goal_context.pending_plan is None
        assert state.goal_context.state.candidates[0].title == '토익 850점'
        assert (await db.get(OnboardingDraft, card['draft_id'])).status == 'superseded'
        assert not (await db.execute(select(Goal))).scalars().all()
    r = await api.post('/chat', headers=auth(USER_A), json=confirm(cid, card['draft_id']))
    assert r.status_code == 409, r.text
    new = (await send(api, cid, '계획 다시 생성'))['ui_blocks'][0]['ref']
    assert new['draft_id'] != card['draft_id'] and new['confirmable']


async def test_explicit_regeneration_after_plan_version_change_creates_fresh_card(api, monkeypatch):
    cid, card = await prepare(api, monkeypatch)
    r = await api.put('/availability', headers=auth(USER_A), json={
        'week_start': '2027-01-11', 'available_minutes': 240, 'source': 'user',
    })
    assert r.status_code == 200, r.text
    new = (await send(api, cid, '계획 다시 생성'))['ui_blocks'][0]['ref']
    assert new['draft_id'] != card['draft_id'] and new['confirmable']
    r = await api.post('/chat', headers=auth(USER_A), json=confirm(cid, new['draft_id']))
    assert r.status_code == 200, r.text
