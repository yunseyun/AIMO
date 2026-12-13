"""목표·마일스톤·작업 보관·복원 (PR #21 초안)."""

from datetime import date

import pytest

from app.models import User
from app.services import goal_service, progress_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

W = "2026-11-23"
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}
H = auth(USER_A)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service):
        monkeypatch.setattr(mod, "today_kst", lambda: date(2026, 11, 25))


@pytest.fixture
async def g(api):
    """마일스톤 2개(기획·구현). 기획: 조사(이번 주 90분). 구현: 코딩(이번 주 120분). 미연결: 메모(미배정)."""
    h = auth(USER_A)
    await api.get("/me", headers=auth(USER_B))
    await api.post("/semesters", json=FALL, headers=h)
    body = {"title": "포트폴리오",
            "milestones": [{"title": "기획", "month_index": 1, "completion_criteria": "c"},
                           {"title": "구현", "month_index": 2, "completion_criteria": "c"}],
            "tasks": [{"title": "조사", "est_minutes": 90, "done_criteria": "c", "milestone_index": 0, "week_start": W},
                      {"title": "코딩", "est_minutes": 120, "done_criteria": "c", "milestone_index": 1, "week_start": W},
                      {"title": "메모", "est_minutes": 30, "done_criteria": "c"}]}
    gid = (await api.post("/goals", json=body, headers=h)).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=h)).json()
    tasks = {t["title"]: t["id"] for m in rm["milestones"] for t in m["tasks"]}
    tasks |= {t["title"]: t["id"] for t in rm["unassigned_tasks"]}
    await api.put("/availability", json={"week_start": W, "available_minutes": 600, "source": "user"}, headers=h)
    return {"goal": gid, "m": {m["title"]: m["id"] for m in rm["milestones"]}, "t": tasks}


def _post(api, path, uid=USER_A):
    return api.post(path, json={}, headers=auth(uid))


async def _remaining(api):
    return (await api.get("/load", params={"week_start": W}, headers=H)).json()["remaining_minutes"]


async def _week_titles(api):
    return [t["title"] for t in (await api.get("/tasks", params={"week_start": W}, headers=H)).json()]


async def _pv(session_factory) -> int:
    async with session_factory() as s:
        return (await s.get(User, USER_A)).plan_version


async def test_archive_task_hides_from_lists_and_load(api, g, session_factory):
    pv = await _pv(session_factory)
    res = await _post(api, f"/tasks/{g['t']['조사']}/archive")
    assert res.status_code == 200 and res.json()["archived_at"] is not None
    assert await _week_titles(api) == ["코딩"]
    assert await _remaining(api) == 120
    assert await _pv(session_factory) == pv + 1
    rm = (await api.get(f"/goals/{g['goal']}/roadmap", headers=H)).json()
    assert rm["milestones"][0]["tasks"] == []
    rm_all = (await api.get(f"/goals/{g['goal']}/roadmap?include_archived=true", headers=H)).json()
    assert [t["title"] for t in rm_all["milestones"][0]["tasks"]] == ["조사"]
    # 단건 조회와 실행 이력 조회는 된다
    assert (await api.get(f"/tasks/{g['t']['조사']}", headers=H)).status_code == 200
    assert (await api.get(f"/tasks/{g['t']['조사']}/progress", headers=H)).status_code == 200

    res = await _post(api, f"/tasks/{g['t']['조사']}/restore")
    assert res.status_code == 200 and res.json()["archived_at"] is None
    assert await _remaining(api) == 210
    assert await _pv(session_factory) == pv + 2


async def test_unassigned_task_archive_keeps_plan_version(api, g, session_factory):
    pv = await _pv(session_factory)
    await _post(api, f"/tasks/{g['t']['메모']}/archive")
    assert await _pv(session_factory) == pv
    assert (await api.get("/tasks?unassigned=true", headers=H)).json() == []


async def test_archive_goal_cascades_and_restore_only_same_group(api, g):
    await _post(api, f"/tasks/{g['t']['메모']}/archive")  # 먼저 따로 보관
    res = await _post(api, f"/goals/{g['goal']}/archive")
    assert res.status_code == 200 and res.json()["archived_at"] is not None
    assert (await api.get("/goals", headers=H)).json() == []
    assert [x["id"] for x in (await api.get("/goals?archived=true", headers=H)).json()] == [g["goal"]]
    assert await _week_titles(api) == [] and await _remaining(api) == 0

    await _post(api, f"/goals/{g['goal']}/restore")
    assert [x["id"] for x in (await api.get("/goals", headers=H)).json()] == [g["goal"]]
    rm = (await api.get(f"/goals/{g['goal']}/roadmap", headers=H)).json()
    assert [m["title"] for m in rm["milestones"]] == ["기획", "구현"]
    assert sorted(await _week_titles(api)) == ["조사", "코딩"]
    assert rm["unassigned_tasks"] == []  # 따로 보관한 메모는 그대로
    assert (await api.get(f"/tasks/{g['t']['메모']}", headers=H)).json()["archived_at"] is not None


async def test_archive_milestone_cascades_to_its_tasks(api, g):
    res = await _post(api, f"/milestones/{g['m']['기획']}/archive")
    assert res.status_code == 200 and res.json()["archived_at"] is not None
    rm = (await api.get(f"/goals/{g['goal']}/roadmap", headers=H)).json()
    assert [m["title"] for m in rm["milestones"]] == ["구현"]
    assert await _week_titles(api) == ["코딩"]
    await _post(api, f"/milestones/{g['m']['기획']}/restore")
    assert sorted(await _week_titles(api)) == ["조사", "코딩"]


async def test_restore_child_while_parent_archived_409(api, g):
    await _post(api, f"/goals/{g['goal']}/archive")
    for path in (f"/milestones/{g['m']['기획']}/restore", f"/tasks/{g['t']['조사']}/restore"):
        res = await _post(api, path)
        assert res.status_code == 409
        assert res.json() == {"detail": "상위 목표나 마일스톤이 보관돼 있어요. 상위 항목을 먼저 복원해 주세요."}


async def test_repeat_is_idempotent(api, g, session_factory):
    first = (await _post(api, f"/goals/{g['goal']}/archive")).json()
    pv = await _pv(session_factory)
    again = await _post(api, f"/goals/{g['goal']}/archive")
    assert again.status_code == 200 and again.json() == first
    assert await _pv(session_factory) == pv
    restored = await _post(api, f"/tasks/{g['t']['메모']}/restore")  # 목표와 함께 보관됨 → 상위 먼저
    assert restored.status_code == 409
    await _post(api, f"/goals/{g['goal']}/restore")
    res = await _post(api, f"/goals/{g['goal']}/restore")
    assert res.status_code == 200 and res.json()["archived_at"] is None


async def test_archived_task_blocks_writes(api, g):
    tid = g["t"]["조사"]
    eid = (await api.post(f"/tasks/{tid}/progress", json={"status": "partial", "percent": 30}, headers=H)).json()["event_id"]
    p = (await api.post("/proposals", json={"week_start": W, "reason": "r", "changes": [{"task_id": tid, "action": "postpone"}]},
                        headers=H)).json()
    await _post(api, f"/tasks/{tid}/archive")
    msg = {"detail": "보관한 작업이에요. 먼저 복원해 주세요."}
    for res in (
        await api.post(f"/tasks/{tid}/progress", json={"status": "done"}, headers=H),
        await api.post(f"/tasks/{tid}/progress/{eid}/corrections", json={"status": "partial", "percent": 40}, headers=H),
        await _post(api, f"/tasks/{tid}/progress/{eid}/undo"),
        await api.post("/proposals", json={"week_start": W, "reason": "r", "changes": [{"task_id": tid, "action": "postpone"}]},
                       headers=H),
    ):
        assert (res.status_code, res.json()) == (409, msg)
    # 보관 전에 만든 조정안은 보관으로 계획 버전이 바뀌어 승인 불가
    assert (await _post(api, f"/proposals/{p['id']}/approve")).status_code == 409


async def test_add_under_archived_parent_409(api, g):
    await _post(api, f"/milestones/{g['m']['기획']}/archive")
    res = await api.post(f"/goals/{g['goal']}/tasks", json={"title": "x", "est_minutes": 10, "done_criteria": "c",
                                                           "milestone_id": g["m"]["기획"]}, headers=H)
    assert res.status_code == 409
    await _post(api, f"/goals/{g['goal']}/archive")
    res = await api.post(f"/goals/{g['goal']}/milestones", json={"title": "x", "month_index": 3, "completion_criteria": "c"},
                         headers=H)
    assert res.status_code == 409


async def test_done_task_archive_keeps_acorns(api, g):
    await api.post(f"/tasks/{g['t']['코딩']}/progress", json={"status": "done"}, headers=H)
    await _post(api, f"/tasks/{g['t']['코딩']}/archive")
    assert (await api.get("/rewards", headers=H)).json()["acorns"] == 4


@pytest.mark.parametrize("kind", ["goals", "milestones", "tasks"])
async def test_other_user_404(api, g, kind):
    rid = {"goals": g["goal"], "milestones": g["m"]["기획"], "tasks": g["t"]["조사"]}[kind]
    for action in ("archive", "restore"):
        assert (await _post(api, f"/{kind}/{rid}/{action}", USER_B)).status_code == 404
        assert (await api.post(f"/{kind}/{rid}/{action}", json={})).status_code == 401
