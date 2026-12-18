"""All opt-in chat features together; real HTTP/DB with deterministic Mock models."""
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.main import app
from app.models import Goal, Semester
from app.routers import chat as chat_router
from app.services import conversation_service, goal_service, semester_service, progress_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 14)


@pytest.fixture
async def integrated(api, monkeypatch):
    clock = [TODAY]
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode="mock", enable_integrated_chat=True,
    )
    for module in (chat_router, conversation_service, goal_service, semester_service, progress_service):
        monkeypatch.setattr(module, "today_kst", lambda: clock[0])
    return api, clock


async def send(api, cid, text, action=None, user=USER_A, expected=200):
    data = {"conversation_id": cid, "message": text}
    if action is not None:
        data["action"] = action
    r = await api.post("/chat", headers=auth(user), json=data)
    assert r.status_code == expected, r.text
    return r.json()


def ref(response, kind):
    return next(b["ref"] for b in response["ui_blocks"] if b["type"] == kind)


async def action(api, cid, kind, draft, **kwargs):
    return await send(api, cid, "카드 선택", {"type": kind, "draft_id": draft}, **kwargs)


async def status(api, cid, draft, expected=200, user=USER_A):
    r = await api.get(f"/conversations/{cid}/drafts/{draft}", headers=auth(user))
    assert r.status_code == expected, r.text
    return r.json()


async def create_semester_draft(api):
    body = {"request_id": str(uuid4())}
    r = await api.post("/chat/start", headers=auth(USER_A), json=body)
    assert r.status_code == 200, r.text
    assert r.json()["assistant_message"] is not None
    assert (await api.post("/chat/start", headers=auth(USER_A), json=body)).json() == r.json()
    cid = r.json()["conversation_id"]
    for text in ("학기 이름: 겨울방학", "시작일 2026-12-14", "종료일 2027-02-28"):
        result = await send(api, cid, text)
    return cid, ref(result, "semester_card")["draft_id"]


async def collect_goal(api, cid, title="토익 850점"):
    for text in (f"목표: {title}", "완료 기준: 공식 성적표 850점 이상", "기한: 미정"):
        result = await send(api, cid, text)
    return ref(result, "goal_card")


async def set_availability(api, cid):
    for text in ("2026-12-14 가용 시간: 480분", "2026-12-21 가용 시간: 480분"):
        await send(api, cid, text)


async def test_integrated_user_journey(integrated, session_factory):
    api, clock = integrated
    cid, sd = await create_semester_draft(api)
    assert (await status(api, cid, sd))["status"] == "pending"
    sem = await action(api, cid, "confirm_semester_draft", sd)
    sid = ref(sem, "semester_card")["semester_id"]
    assert (await status(api, cid, sd))["result"] == {"semester_id": sid}
    await set_availability(api, cid)
    goal = await collect_goal(api, cid)
    assert goal["confirmable"]
    gd = goal["draft_id"]
    saved = await action(api, cid, "confirm_goal_draft", gd)
    gid = ref(saved, "goal_card")["goal_ids"][0]
    tid = ref(saved, "task_card")["task_id"]
    assert (await status(api, cid, gd))["result"] == {"goal_ids": [gid]}
    assert (await action(api, cid, "confirm_goal_draft", gd)) == saved
    tasks = await send(api, cid, "이번 주 할 일 알려줘")
    assert ref(tasks, "task_card")["task_id"] == tid
    # 가용 시간 변경으로 실제 조정안이 생성되지만 승인 전에는 작업을 변경하지 않는다.
    proposal = await send(api, cid, "이번 주 가용 시간: 0분")
    pid = ref(proposal, "replan_card")["proposal_id"]
    before = (await api.get(f"/tasks/{tid}", headers=auth(USER_A))).json()
    assert before["week_start"] == "2026-12-14"
    assert (await api.post(f"/proposals/{pid}/reject", headers=auth(USER_A))).status_code == 200
    load = (await api.get("/load", params={"week_start": "2026-12-14"}, headers=auth(USER_A))).json()
    assert load["available_minutes"] == 0 and load["remaining_minutes"] == 30
    await send(api, cid, "이번 주 가용 시간: 480분")
    proposal = await send(api, cid, f"작업 #{tid} 예상 시간 60분으로 바꿔줘")
    pid = ref(proposal, "replan_card")["proposal_id"]
    assert (await api.post(f"/proposals/{pid}/approve", headers=auth(USER_A))).status_code == 200
    assert (await api.get(f"/tasks/{tid}", headers=auth(USER_A))).json()["est_minutes"] == 60
    await send(api, cid, f"작업 #{tid} 절반 했어")
    assert (await api.get(f"/tasks/{tid}", headers=auth(USER_A))).json()["progress_percent"] == 50
    await send(api, cid, f"작업 #{tid} 완료했어")
    await send(api, cid, f"작업 #{tid} 완료했어")
    rewards = (await api.get("/rewards", headers=auth(USER_A))).json()
    assert rewards["acorns"] == 1  # 원래 계획의 30분 기준, 중복 완료는 미지급
    completed = await send(api, cid, f"목표 #{gid} 달성했어")
    assert "새로운 목표" in completed["content"]
    assert (await api.get("/rewards", headers=auth(USER_A))).json()["acorns"] == 31
    # 다음 학기를 수집해도 이전 학기의 실제 목표 및 이력을 유지한다.
    clock[0] = date(2027, 3, 1)
    start = await api.post("/chat/start", headers=auth(USER_A), json={"conversation_id": cid, "request_id": str(uuid4())})
    assert start.status_code == 200, start.text
    assert "종료" in start.json()["assistant_message"]["content"]
    for text in ("학기 이름: 새 학기", "시작일 2027-03-02", "종료일 2027-06-30"):
        result = await send(api, cid, text)
    new_sd = ref(result, "semester_card")["draft_id"]
    new_sid = ref(await action(api, cid, "confirm_semester_draft", new_sd), "semester_card")["semester_id"]
    assert new_sid != sid
    async with session_factory() as db:
        assert len((await db.execute(select(Semester))).scalars().all()) == 2
        old = await db.get(Goal, gid)
        assert old.semester_id == sid and old.status == "done"


async def test_availability_during_goal_collection_keeps_goal(integrated):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    await action(api, cid, "confirm_semester_draft", sd)
    for text in ('목표: 토익 850점','완료 기준: 공식 성적표 850점 이상','기한: 미정'):
        result = await send(api,cid,text)
    assert '가용 시간 확인: 2026-12-14' in result['content'] and not result['ui_blocks']
    first = await send(api,cid,'8시간')
    assert '가용 시간 확인: 2026-12-21' in first['content'] and not first['ui_blocks']
    new = ref(await send(api,cid,'2026-12-21 가용 시간: 480분'),'goal_card')
    assert new['confirmable'] and new['goals'][0]['title']=='토익 850점'
    assert new['goals'][0]['deadline'] is None
    assert (await api.get('/goals',headers=auth(USER_A))).json()==[]
    await action(api,cid,'confirm_goal_draft',new['draft_id'])


async def test_reject_semester_and_history_lookup(integrated, session_factory):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    assert (await status(api, cid, sd))["kind"] == "semester"
    first = await action(api, cid, "reject_onboarding_draft", sd)
    assert ref(first, "semester_card")["status"] == "rejected"
    assert (await action(api, cid, "reject_onboarding_draft", sd)) == first
    assert (await status(api, cid, sd))["status"] == "rejected"
    await action(api, cid, "confirm_semester_draft", sd, expected=409)
    await status(api, cid, sd, expected=404, user=USER_B)
    await status(api, cid, "not-a-draft", expected=404)
    async with session_factory() as db:
        assert not (await db.execute(select(Semester))).scalars().all()


async def test_reject_goal_preserves_availability_and_saved_semester(integrated, session_factory):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    await action(api, cid, "confirm_semester_draft", sd)
    await set_availability(api, cid)
    draft = await collect_goal(api, cid)
    gd = draft["draft_id"]
    await action(api, cid, "reject_onboarding_draft", gd, expected=404, user=USER_B)
    await action(api, cid, "reject_onboarding_draft", gd)
    assert (await status(api, cid, gd))["status"] == "rejected"
    await action(api, cid, "confirm_goal_draft", gd, expected=409)
    await action(api, cid, "reject_onboarding_draft", sd, expected=409)
    load = (await api.get("/load", params={"week_start": "2026-12-14"}, headers=auth(USER_A))).json()
    assert load["available_minutes"] == 480
    async with session_factory() as db:
        assert len((await db.execute(select(Semester))).scalars().all()) == 1
        assert not (await db.execute(select(Goal))).scalars().all()


async def test_explicit_goal_field_not_replan_request(integrated):
    api, _ = integrated
    cid, sd = await create_semester_draft(api)
    await action(api, cid, "confirm_semester_draft", sd)
    title = "이번 주 가용 시간 4시간 활용"
    for text in (f'목표: {title}','완료 기준: 공식 성적표 850점 이상','기한: 미정'):
        result=await send(api,cid,text)
    assert '가용 시간 확인:' in result['content'] and not result['ui_blocks']
    load = (await api.get("/load", params={"week_start": "2026-12-14"}, headers=auth(USER_A))).json()
    assert load["available_minutes"] is None
    first = await send(api, cid, '2026-12-14 가용 시간: 480분')
    assert '가용 시간 확인: 2026-12-21' in first['content'] and not first['ui_blocks']
    # 마지막 주차의 가용 시간 입력에서 자동으로 생성된 카드를 확인한다.
    final = await send(api, cid, '2026-12-21 가용 시간: 480분')
    draft = ref(final, 'goal_card')
    assert draft['goals'][0]['title'] == title and draft['confirmable']
    assert (await api.get('/goals', headers=auth(USER_A))).json() == []
    # 동일한 계획의 재요청은 새 카드를 발급하지 않으며 기존 카드는 확정 가능하다.
    repeated = await send(api, cid, '계획 다시 생성')
    assert '최신 목표 카드' in repeated['content'] and not repeated['ui_blocks']
    assert (await status(api, cid, draft['draft_id']))['status'] == 'pending'
    await action(api, cid, 'confirm_goal_draft', draft['draft_id'])
    goals = (await api.get('/goals', headers=auth(USER_A))).json()
    assert len(goals) == 1 and goals[0]['title'] == title
