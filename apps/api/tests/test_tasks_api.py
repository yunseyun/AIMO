from datetime import date

import pytest

from app.models import User
from app.services import goal_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}
THIS_MON = "2026-11-30"  # 오늘(2026-12-02, 수)이 속한 주
LAST_MON = "2026-11-23"

GOAL = {
    "title": "포트폴리오 프로젝트 완성",
    "milestones": [
        {"title": "기획 확정", "month_index": 1, "completion_criteria": "주제 확정"},
        {"title": "데모 완성", "month_index": 2, "completion_criteria": "시연 가능"},
    ],
    "tasks": [
        {"title": "지난주 조사", "est_minutes": 60, "milestone_index": 0, "done_criteria": "메모", "week_start": LAST_MON},
        {"title": "이번 주 기획", "est_minutes": 90, "milestone_index": 0, "done_criteria": "문서", "week_start": THIS_MON},
        {"title": "미배정 자료", "est_minutes": 30, "done_criteria": "링크 5개"},
    ],
}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    today = date(2026, 12, 2)
    monkeypatch.setattr(goal_service, "today_kst", lambda: today)
    monkeypatch.setattr(time_utils, "today_kst", lambda: today)


@pytest.fixture
async def goal_a(api):
    assert (await api.post("/semesters", json=FALL, headers=auth(USER_A))).status_code == 201
    res = await api.post("/goals", json=GOAL, headers=auth(USER_A))
    assert res.status_code == 201
    roadmap = (await api.get(f"/goals/{res.json()['id']}/roadmap", headers=auth(USER_A))).json()
    tasks = {t["title"]: t for m in roadmap["milestones"] for t in m["tasks"]}
    tasks.update({t["title"]: t for t in roadmap["unassigned_tasks"]})
    return {"goal": res.json(), "milestones": roadmap["milestones"], "tasks": tasks}


async def _plan_version(session_factory, user_id=USER_A) -> int:
    async with session_factory() as s:
        return (await s.get(User, user_id)).plan_version


# ---- GET /tasks ----

async def test_list_defaults_to_this_week(api, goal_a):
    res = await api.get("/tasks", headers=auth(USER_A))
    assert res.status_code == 200
    assert [t["title"] for t in res.json()] == ["이번 주 기획"]


async def test_list_specific_week(api, goal_a):
    res = await api.get("/tasks", params={"week_start": LAST_MON}, headers=auth(USER_A))
    assert [t["title"] for t in res.json()] == ["지난주 조사"]


async def test_list_empty_week(api, goal_a):
    res = await api.get("/tasks", params={"week_start": "2026-12-07"}, headers=auth(USER_A))
    assert res.status_code == 200 and res.json() == []


async def test_list_unassigned(api, goal_a):
    res = await api.get("/tasks", params={"unassigned": "true"}, headers=auth(USER_A))
    assert [t["title"] for t in res.json()] == ["미배정 자료"]


async def test_list_status_filter(api, goal_a):
    assert len((await api.get("/tasks", params={"status": "todo"}, headers=auth(USER_A))).json()) == 1
    assert (await api.get("/tasks", params={"status": "done"}, headers=auth(USER_A))).json() == []


@pytest.mark.parametrize(
    "params",
    [
        {"unassigned": "true", "week_start": THIS_MON},
        {"week_start": "2026-12-02"},  # 수요일
        {"week_start": "not-a-date"},
        {"status": "finished"},
    ],
)
async def test_list_invalid_422(api, goal_a, params):
    res = await api.get("/tasks", params=params, headers=auth(USER_A))
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], str)


async def test_list_only_own_tasks(api, goal_a):
    assert (await api.get("/tasks", headers=auth(USER_B))).json() == []
    assert (await api.get("/tasks", params={"unassigned": "true"}, headers=auth(USER_B))).json() == []


# ---- GET /tasks/{id} ----

async def test_get_task(api, goal_a):
    t = goal_a["tasks"]["이번 주 기획"]
    res = await api.get(f"/tasks/{t['id']}", headers=auth(USER_A))
    assert res.status_code == 200 and res.json() == t


async def test_get_other_users_task_404(api, goal_a):
    t = goal_a["tasks"]["이번 주 기획"]
    for uid, tid in ((USER_B, t["id"]), (USER_A, 9999)):
        res = await api.get(f"/tasks/{tid}", headers=auth(uid))
        assert res.status_code == 404
        assert res.json() == {"detail": "작업을 찾을 수 없습니다."}


# ---- POST /goals/{id}/tasks ----

async def test_add_task_201(api, goal_a, session_factory):
    m1 = goal_a["milestones"][0]
    before = await _plan_version(session_factory)
    body = {"title": "기능 후보 정리", "est_minutes": 45, "done_criteria": "핵심 기능 3개 작성",
            "milestone_id": m1["id"], "week_start": THIS_MON}
    res = await api.post(f"/goals/{goal_a['goal']['id']}/tasks", json=body, headers=auth(USER_A))
    assert res.status_code == 201
    t = res.json()
    assert t == {"id": t["id"], "goal_id": goal_a["goal"]["id"], "milestone_id": m1["id"], "title": "기능 후보 정리",
                 "est_minutes": 45, "done_criteria": "핵심 기능 3개 작성", "week_start": THIS_MON,
                 "status": "todo", "progress_percent": 0, "archived_at": None}
    assert await _plan_version(session_factory) == before + 1
    titles = [x["title"] for x in (await api.get("/tasks", headers=auth(USER_A))).json()]
    assert titles == ["이번 주 기획", "기능 후보 정리"]


async def test_add_unassigned_task_keeps_plan_version(api, goal_a, session_factory):
    before = await _plan_version(session_factory)
    body = {"title": "나중에", "est_minutes": 20, "done_criteria": "c"}
    res = await api.post(f"/goals/{goal_a['goal']['id']}/tasks", json=body, headers=auth(USER_A))
    assert res.status_code == 201
    assert res.json()["milestone_id"] is None and res.json()["week_start"] is None
    assert await _plan_version(session_factory) == before


async def test_add_task_to_other_users_goal_404(api, goal_a):
    body = {"title": "x", "est_minutes": 10, "done_criteria": "c"}
    for uid, gid in ((USER_B, goal_a["goal"]["id"]), (USER_A, 9999)):
        res = await api.post(f"/goals/{gid}/tasks", json=body, headers=auth(uid))
        assert res.status_code == 404
        assert res.json() == {"detail": "목표를 찾을 수 없습니다."}


async def test_add_task_milestone_of_other_goal_422(api, goal_a):
    other = (await api.post("/goals", json={"title": "다른 목표", "milestones": [
        {"title": "m", "month_index": 1, "completion_criteria": "c"}]}, headers=auth(USER_A))).json()
    other_m = (await api.get(f"/goals/{other['id']}/roadmap", headers=auth(USER_A))).json()["milestones"][0]
    body = {"title": "x", "est_minutes": 10, "done_criteria": "c", "milestone_id": other_m["id"]}
    res = await api.post(f"/goals/{goal_a['goal']['id']}/tasks", json=body, headers=auth(USER_A))
    assert res.status_code == 422
    assert res.json() == {"detail": "milestone_id가 이 목표의 마일스톤이 아닙니다."}


@pytest.mark.parametrize(
    "body",
    [
        {"title": "", "est_minutes": 10, "done_criteria": "c"},
        {"title": "x", "est_minutes": -1, "done_criteria": "c"},
        {"title": "x", "est_minutes": 10},
        {"title": "x", "est_minutes": 10, "done_criteria": "c", "week_start": "2026-12-01"},  # 화요일
    ],
)
async def test_add_task_invalid_422(api, goal_a, body):
    res = await api.post(f"/goals/{goal_a['goal']['id']}/tasks", json=body, headers=auth(USER_A))
    assert res.status_code == 422


# ---- PATCH /tasks/{id} ----

async def test_patch_task(api, goal_a, session_factory):
    t = goal_a["tasks"]["이번 주 기획"]
    before = await _plan_version(session_factory)
    res = await api.patch(f"/tasks/{t['id']}", json={"done_criteria": "기획 문서 1쪽"}, headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == {**t, "done_criteria": "기획 문서 1쪽"}  # 보내지 않은 title은 유지
    assert await _plan_version(session_factory) == before
    assert (await api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json()["done_criteria"] == "기획 문서 1쪽"


@pytest.mark.parametrize(
    "body",
    [
        {"title": None},
        {"done_criteria": None},
        {"title": ""},
        {"est_minutes": 30},  # 예상 시간은 조정안으로
        {"week_start": THIS_MON},  # 주 배정은 조정안으로
        {"status": "done"},  # 상태는 실행 기록으로
    ],
)
async def test_patch_rejects_other_fields_and_null_422(api, goal_a, body):
    t = goal_a["tasks"]["이번 주 기획"]
    res = await api.patch(f"/tasks/{t['id']}", json=body, headers=auth(USER_A))
    assert res.status_code == 422
    assert (await api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json() == t


async def test_patch_other_users_task_404(api, goal_a):
    t = goal_a["tasks"]["이번 주 기획"]
    res = await api.patch(f"/tasks/{t['id']}", json={"title": "해킹"}, headers=auth(USER_B))
    assert res.status_code == 404
    assert (await api.get(f"/tasks/{t['id']}", headers=auth(USER_A))).json()["title"] == "이번 주 기획"


async def test_requires_auth(api):
    assert (await api.get("/tasks")).status_code == 401
    assert (await api.get("/tasks/1")).status_code == 401
    assert (await api.patch("/tasks/1", json={"title": "x"})).status_code == 401
    assert (await api.post("/goals/1/tasks", json={})).status_code == 401


# ---- POST /goals 계획 버전 ----

async def test_create_goal_with_assigned_tasks_bumps_plan_version(api, session_factory):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    await api.post("/goals", json={"title": "주 미배정만", "tasks": [
        {"title": "x", "est_minutes": 10, "done_criteria": "c"}]}, headers=auth(USER_A))
    assert await _plan_version(session_factory) == 0
    await api.post("/goals", json=GOAL, headers=auth(USER_A))
    assert await _plan_version(session_factory) == 1
