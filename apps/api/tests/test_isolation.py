"""다른 사용자 데이터 격리 (S-03 2번 검증 기준, CLAUDE.md 원칙 8).

계정 A의 데이터를 만들고, 계정 B의 토큰으로 ID가 들어가는 모든 경로를 호출한다.
- 모든 요청이 404여야 하고, A의 데이터는 바뀌지 않아야 한다.
- 새 경로가 추가되면 PARAM_KEYS·BODIES에 없을 때 테스트가 실패해 빠뜨리지 않게 한다.
"""

import re
from datetime import date

import httpx
import pytest

from app.agents.chat_state import ChatAgentState
from app.agents.semester_setting import SemesterCollection, collect_semester
from app.config import Settings, get_settings
from app.db.session import get_db
from app.main import create_app
from app.services import conversation_service
from tests.conftest import TEST_JWT_SECRET, TEST_SUPABASE_URL, USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

# 경로 파라미터 → A의 리소스 키
PARAM_KEYS = {
    "goal_id": "goal", "milestone_id": "milestone", "task_id": "task", "event_id": "event",
    "proposal_id": "proposal", "memory_id": "memory", "conversation_id": "conversation", "semester_id": "semester",
    "draft_id": "draft",
}
# 사용자 단위 경로(ID 없음)이거나 주차를 받는 경로: 다른 사용자 ID를 넣을 수 없어 이 테스트 대상이 아니다
NOT_ID_PATHS = {"/availability/{week_start}/confirm", "/availability/{week_start}/undo"}
# 요청 검증을 통과해 서비스까지 가는 최소 본문
BODIES = {
    ("POST", "/tasks/{task_id}/progress"): {"status": "done"},
    ("POST", "/tasks/{task_id}/progress/{event_id}/corrections"): {"status": "done"},
    ("POST", "/goals/{goal_id}/tasks"): {"title": "x", "est_minutes": 10, "done_criteria": "c"},
    ("POST", "/goals/{goal_id}/milestones"): {"title": "x", "month_index": 1, "completion_criteria": "c"},
    ("PATCH", "/semesters/{semester_id}"): {"name": "x"},
    ("PATCH", "/goals/{goal_id}"): {"title": "x"},
    ("PATCH", "/milestones/{milestone_id}"): {"title": "x"},
    ("PATCH", "/tasks/{task_id}"): {"title": "x"},
    ("PATCH", "/memories/{memory_id}"): {"content": "x"},
}


@pytest.fixture
async def dev_api(session_factory):
    settings = Settings(supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET, enable_dev_routes=True)
    app = create_app(settings)

    async def _db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_settings] = lambda: settings
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield app, c


async def _a_data(api, session_factory) -> dict[str, int | str]:
    h = auth(USER_A)
    seed = (await api.post("/dev/seed", headers=h)).json()
    rm = (await api.get(f"/goals/{seed['goal_id']}/roadmap", headers=h)).json()
    task = seed["task_ids"]["유사 서비스 조사"]
    event = (await api.get(f"/tasks/{task}/progress", headers=h)).json()[-1]["id"]
    proposal = (await api.post("/proposals", json={"week_start": seed["week_start"], "reason": "r", "changes": [
        {"task_id": seed["task_ids"]["발표 자료 목차"], "action": "postpone"}]}, headers=h)).json()["id"]
    async with session_factory() as s:
        conv = (await conversation_service.start_conversation(s, USER_A)).id
    # 실제 수집 로직으로 A의 미확정 초안을 만들고 카드와 상태를 함께 저장한다.
    # 고정 기준일은 테스트 데이터 생성에만 사용하며 실제 학기는 변경하지 않는다.
    text = "학기 이름: 격리 테스트"
    response, collection = collect_semester(
        text, SemesterCollection(start_date=date(2026, 12, 14), end_date=date(2027, 2, 28)),
        reference_date=date(2026, 12, 14),
    )
    draft_id = collection.draft_id
    assert draft_id is not None
    async with session_factory() as s:
        await conversation_service.save_chat_turn(
            s, USER_A, conv, user_content=text, assistant_content=response.content,
            assistant_ui_blocks=response.ui_blocks,
            agent_state=ChatAgentState(semester_collection=collection).to_storage(),
            expected_state_version=0,
        )
    # 존재하지 않는 ID로 404만 받는 허술한 검사가 되지 않도록 소유자 조회도 확인한다.
    owner = await api.get(f"/conversations/{conv}/drafts/{draft_id}", headers=h)
    assert owner.status_code == 200, owner.text
    assert owner.json()["status"] == "pending"
    return {"goal": seed["goal_id"], "milestone": rm["milestones"][0]["id"], "task": task, "event": event,
            "proposal": proposal, "memory": seed["memory_id"], "conversation": conv, "semester": seed["semester_id"],
            "draft": draft_id}


async def _snapshot(api, ids) -> dict:
    h = auth(USER_A)
    return {
        "goals": (await api.get("/goals", headers=h)).json(),
        "roadmap": (await api.get(f"/goals/{ids['goal']}/roadmap", headers=h)).json(),
        "events": (await api.get(f"/tasks/{ids['task']}/progress", headers=h)).json(),
        "proposal": (await api.get(f"/proposals/{ids['proposal']}", headers=h)).json(),
        "memories": (await api.get("/memories", headers=h)).json(),
        "messages": (await api.get(f"/conversations/{ids['conversation']}/messages", headers=h)).json(),
        "semester": (await api.get("/semesters/current", headers=h)).json(),
        "draft": (await api.get(f"/conversations/{ids['conversation']}/drafts/{ids['draft']}", headers=h)).json(),
        "rewards": (await api.get("/rewards", headers=h)).json(),
    }


async def test_other_user_gets_404_on_every_id_path_and_data_unchanged(dev_api, session_factory):
    app, api = dev_api
    ids = await _a_data(api, session_factory)
    await api.get("/me", headers=auth(USER_B))
    before = await _snapshot(api, ids)

    checked = []
    for path, item in app.openapi()["paths"].items():
        params = re.findall(r"{(\w+)}", path)
        if not params or path in NOT_ID_PATHS:
            continue
        url = path
        for p in params:
            assert p in PARAM_KEYS, f"새 경로 파라미터 {p} ({path}): PARAM_KEYS에 추가하세요"
            url = url.replace("{" + p + "}", str(ids[PARAM_KEYS[p]]))
        for method in item:
            m = method.upper()
            body = BODIES.get((m, path), {} if m in ("POST", "PATCH", "PUT") else None)
            res = await api.request(m, url, json=body, headers=auth(USER_B))
            assert res.status_code == 404, f"{m} {path} → {res.status_code} {res.text}"
            checked.append(f"{m} {path}")

    assert "GET /conversations/{conversation_id}/drafts/{draft_id}" in checked
    assert len(checked) >= 30
    assert await _snapshot(api, ids) == before


async def test_lists_and_aggregates_only_own_data(dev_api, session_factory):
    _, api = dev_api
    await _a_data(api, session_factory)
    hb = auth(USER_B)
    for path in ("/goals", "/goals?archived=true", "/tasks", "/tasks?unassigned=true", "/memories", "/conversations"):
        assert (await api.get(path, headers=hb)).json() == [], path
    assert (await api.get("/rewards", headers=hb)).json()["history"] == []
    load = (await api.get("/load", headers=hb)).json()
    assert load["remaining_minutes"] == 0 and load["available_minutes"] is None
    assert (await api.get("/semesters/current", headers=hb)).status_code == 404
