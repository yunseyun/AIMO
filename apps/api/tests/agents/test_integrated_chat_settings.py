from app.config import Settings
from app.schemas.chat import ChatRequest
from pydantic import ValidationError
import pytest

FLAGS = ("enable_goal_chat", "enable_semester_onboarding", "enable_task_chat",
         "enable_replan_chat", "enable_onboarding_followup", "enable_memory_chat", "enable_review_chat")


def test_integrated_opt_in_enables_all_flags(monkeypatch):
    for field in (*FLAGS, "enable_integrated_chat"):
        monkeypatch.delenv(field.upper(), raising=False)
    assert not any(getattr(Settings(_env_file=None), field) for field in FLAGS)
    settings = Settings(_env_file=None, enable_integrated_chat=True)
    assert all(getattr(settings, field) for field in FLAGS)
    isolated = Settings(_env_file=None, enable_task_chat=True)
    assert isolated.enable_task_chat and not isolated.enable_goal_chat


def test_reject_action_does_not_accept_payload_override():
    request = {"conversation_id": 1, "message": "취소", "action": {
        "type": "reject_onboarding_draft", "draft_id": "s-1"}}
    assert ChatRequest.model_validate(request).action.type == "reject_onboarding_draft"
    request["action"]["status"] = "saved"
    with pytest.raises(ValidationError):
        ChatRequest.model_validate(request)


def test_draft_status_uses_ledger_and_receipt(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from app.services import onboarding_draft_service as svc
    from app.errors import NotFoundError

    draft = "s-1"
    # Cache removal or stale JSON must not change the authoritative ledger status.
    conv = SimpleNamespace(id=1, agent_state={"semester_collection": None})
    row = SimpleNamespace(draft_id=draft, conversation_id=1, kind="semester",
                          status="pending", result=None, decision_message_id=None)

    async def get(db, conversation_id, draft_id):
        return row if (conversation_id, draft_id) == (1, draft) else None

    monkeypatch.setattr(svc.repo, "get", get)
    state, found = asyncio.run(svc.status(None, conv, draft))
    assert found is row and state.status == "pending" and state.result is None
    row.status = "superseded"
    conv.agent_state["semester_collection"] = {"draft_id": draft}
    state, _ = asyncio.run(svc.status(None, conv, draft))
    assert state.status == "superseded"

    # A saved result is read from its ledger, not from legacy confirmation caches.
    # Use a distinct saved row: a superseded row cannot transition to saved in production.
    row = SimpleNamespace(draft_id=draft, conversation_id=1, kind="semester",
                          status="saved", result={"semester_id": 7}, decision_message_id=11)
    conv.agent_state["semester_confirmations"] = {}
    msg = SimpleNamespace(id=11, conversation_id=1, role="assistant", ui_blocks=[{
        "type": "semester_card", "ref": {"draft_id": draft, "status": "saved", "semester_id": 7}}])

    async def get_message(model, message_id):
        assert model is svc.Message and message_id == 11
        return msg

    state, found = asyncio.run(svc.status(None, conv, draft))
    assert state.status == "saved" and state.result == {"semester_id": 7}
    assert asyncio.run(svc.receipt(SimpleNamespace(get=get_message), found)) is msg
    with pytest.raises(NotFoundError):
        asyncio.run(svc.status(None, conv, "missing"))
    with pytest.raises(NotFoundError):
        asyncio.run(svc.status(None, SimpleNamespace(id=2), draft))
