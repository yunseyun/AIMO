from datetime import date

import pytest
from pydantic import ValidationError

from app.errors import NotFoundError
from app.models import ChangeProposal
from app.schemas.conversation import MessageCreate
from app.services import conversation_service
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio


@pytest.fixture
async def users(api):
    await api.get("/conversations", headers=auth(USER_A))  # User 행 생성
    await api.get("/conversations", headers=auth(USER_B))


async def _start(session_factory, uid=USER_A):
    async with session_factory() as s:
        return (await conversation_service.start_conversation(s, uid)).id


async def _say(session_factory, cid, role, content, ui_blocks=(), uid=USER_A):
    async with session_factory() as s:
        return await conversation_service.add_message(
            s, uid, cid, MessageCreate(role=role, content=content, ui_blocks=list(ui_blocks))
        )


async def test_messages_saved_and_listed_in_order(api, users, session_factory):
    cid = await _start(session_factory)
    await _say(session_factory, cid, "user", "이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘.")
    reply = await _say(session_factory, cid, "assistant", "이대로 조정할까요?",
                       [{"type": "replan_card", "ref": {"proposal_id": 12}}])

    res = await api.get(f"/conversations/{cid}/messages", headers=auth(USER_A))
    assert res.status_code == 200
    body = res.json()
    assert [(m["role"], m["content"]) for m in body] == [
        ("user", "이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘."), ("assistant", "이대로 조정할까요?")]
    assert body[0]["ui_blocks"] == []
    assert body[1] | {"created_at": None} == {
        "id": reply.id, "conversation_id": cid, "role": "assistant", "content": "이대로 조정할까요?",
        "ui_blocks": [{"type": "replan_card", "ref": {"proposal_id": 12}}], "created_at": None}


async def test_list_conversations_recent_first_with_title(api, users, session_factory):
    first = await _start(session_factory)
    second = await _start(session_factory)
    await _say(session_factory, second, "user", "포트폴리오를 만들고 싶어")
    await _say(session_factory, first, "user", "x" * 100)  # 가장 최근 메시지

    res = await api.get("/conversations", headers=auth(USER_A))
    assert res.status_code == 200
    assert [(c["id"], c["title"]) for c in res.json()] == [(first, "x" * 40), (second, "포트폴리오를 만들고 싶어")]
    assert (await api.get("/conversations", headers=auth(USER_B))).json() == []


async def test_title_from_first_user_message_only(users, session_factory):
    cid = await _start(session_factory)
    await _say(session_factory, cid, "assistant", "안녕하세요")
    await _say(session_factory, cid, "user", "첫 질문")
    await _say(session_factory, cid, "user", "두 번째 질문")
    async with session_factory() as s:
        assert (await conversation_service.get_conversation(s, USER_A, cid)).title == "첫 질문"


async def test_recent_messages_limit_oldest_first(users, session_factory):
    cid = await _start(session_factory)
    for i in range(5):
        await _say(session_factory, cid, "user", f"m{i}")
    async with session_factory() as s:
        recent = await conversation_service.list_messages(s, USER_A, cid, limit=2)
    assert [m.content for m in recent] == ["m3", "m4"]


async def test_other_users_conversation_404(api, users, session_factory):
    cid = await _start(session_factory)
    await _say(session_factory, cid, "user", "비밀")
    res = await api.get(f"/conversations/{cid}/messages", headers=auth(USER_B))
    assert res.status_code == 404 and res.json() == {"detail": "대화를 찾을 수 없습니다."}
    assert (await api.get("/conversations/9999/messages", headers=auth(USER_A))).status_code == 404
    with pytest.raises(NotFoundError):
        await _say(session_factory, cid, "user", "끼어들기", uid=USER_B)


async def test_requires_auth(api):
    assert (await api.get("/conversations")).status_code == 401
    assert (await api.get("/conversations/1/messages")).status_code == 401


@pytest.mark.parametrize(
    "data",
    [
        {"role": "system", "content": "x"},
        {"role": "user", "content": ""},
        {"role": "assistant", "content": "x", "ui_blocks": [{"type": "html", "ref": {}}]},
        {"role": "assistant", "content": "x", "ui_blocks": [{"type": "task_card", "ref": {}, "html": "<b>"}]},
    ],
)
def test_invalid_message_rejected(data):
    with pytest.raises(ValidationError):
        MessageCreate(**data)


async def test_pending_proposal_set_and_clear(users, session_factory):
    cid = await _start(session_factory)
    async with session_factory() as s:
        async with s.begin():
            p = ChangeProposal(user_id=USER_A, week_start=date(2026, 11, 23), base_plan_version=0, reason="r",
                               changes=[], impact={})
            s.add(p)
        pid = p.id
    async with session_factory() as s:
        assert (await conversation_service.set_pending_proposal(s, USER_A, cid, pid)).pending_proposal_id == pid
    async with session_factory() as s:
        assert (await conversation_service.set_pending_proposal(s, USER_A, cid, None)).pending_proposal_id is None


async def test_pending_proposal_of_other_user_404(users, session_factory):
    cid_b = await _start(session_factory, USER_B)
    async with session_factory() as s:
        async with s.begin():
            p = ChangeProposal(user_id=USER_A, week_start=date(2026, 11, 23), base_plan_version=0, reason="r",
                               changes=[], impact={})
            s.add(p)
        pid = p.id
    async with session_factory() as s:
        with pytest.raises(NotFoundError):
            await conversation_service.set_pending_proposal(s, USER_B, cid_b, pid)


# ---- 대화 삭제 (PR #21 초안) ----

async def _memory(session_factory, evidence, uid=USER_A):
    from app.schemas.memory import MemoryCreate
    from app.services import memory_service

    async with session_factory() as s:
        return (await memory_service.create_memory(s, uid, MemoryCreate(
            kind="stated", content="코딩은 짧게", source="user_message", evidence=evidence))).id


async def _proposal(session_factory, status="pending", uid=USER_A):
    async with session_factory() as s:
        async with s.begin():
            p = ChangeProposal(user_id=uid, week_start=date(2026, 11, 23), base_plan_version=0, reason="r",
                               changes=[], impact={}, status=status)
            s.add(p)
        return p.id


async def test_delete_conversation(api, users, session_factory):
    from app.models import ChangeProposal as CP
    from app.models import Memory

    cid = await _start(session_factory)
    keep_cid = await _start(session_factory)
    m1 = await _say(session_factory, cid, "user", "코딩은 짧게 나눠 줘")
    other = await _say(session_factory, keep_cid, "user", "다른 대화")
    pending = await _proposal(session_factory)
    approved = await _proposal(session_factory, "approved")
    pointed = await _proposal(session_factory)
    await _say(session_factory, cid, "assistant", "조정할까요?",
               [{"type": "replan_card", "ref": {"proposal_id": pending}},
                {"type": "replan_card", "ref": {"proposal_id": approved}}])
    async with session_factory() as s:
        await conversation_service.set_pending_proposal(s, USER_A, cid, pointed)
    mem = await _memory(session_factory, [{"message_id": m1.id}, {"message_id": other.id}, {"event_id": 3}])

    res = await api.delete(f"/conversations/{cid}", headers=auth(USER_A))
    assert res.status_code == 204 and res.content == b""
    assert [c["id"] for c in (await api.get("/conversations", headers=auth(USER_A))).json()] == [keep_cid]
    assert (await api.get(f"/conversations/{cid}/messages", headers=auth(USER_A))).status_code == 404
    async with session_factory() as s:
        assert (await s.get(Memory, mem)).evidence == [{"message_id": other.id}, {"event_id": 3}]
        assert [(await s.get(CP, pid)).status for pid in (pending, approved, pointed)] == [
            "rejected", "approved", "rejected"]
    assert (await api.delete(f"/conversations/{cid}", headers=auth(USER_A))).status_code == 404


async def test_delete_other_users_conversation_404(api, users, session_factory):
    cid = await _start(session_factory)
    assert (await api.delete(f"/conversations/{cid}", headers=auth(USER_B))).status_code == 404
    assert (await api.delete(f"/conversations/{cid}")).status_code == 401
    assert len((await api.get("/conversations", headers=auth(USER_A))).json()) == 1
