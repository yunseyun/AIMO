"""전체 재계획 변경 이력 (GET /proposals)."""

from datetime import date

import pytest

from app.services import goal_service, progress_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

W, NEXT = "2026-11-23", "2026-11-30"
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service):
        monkeypatch.setattr(mod, "today_kst", lambda: date(2026, 11, 25))


@pytest.fixture
async def ids(api):
    h = auth(USER_A)
    await api.get("/me", headers=auth(USER_B))
    await api.post("/semesters", json=FALL, headers=h)
    goal = {"title": "포트폴리오", "tasks": [
        {"title": t, "est_minutes": 90, "done_criteria": "c", "week_start": W} for t in ("자료 조사", "발표 초안", "목차")]}
    gid = (await api.post("/goals", json=goal, headers=h)).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=h)).json()
    return {t["title"]: t["id"] for t in rm["unassigned_tasks"]}


async def _propose(api, changes, reason="r"):
    res = await api.post("/proposals", json={"week_start": W, "reason": reason, "changes": changes},
                         headers=auth(USER_A))
    assert res.status_code == 201
    return res.json()["id"]


def _list(api, query="", uid=USER_A):
    return api.get(f"/proposals{query}", headers=auth(uid))


@pytest.fixture
async def history(api, ids):
    """approved → reverted, rejected, approved, pending 순서로 4개."""
    h = auth(USER_A)
    reverted = await _propose(api, [{"task_id": ids["발표 초안"], "action": "assign_week", "week_start": NEXT}], "다음 주로")
    await api.post(f"/proposals/{reverted}/approve", json={}, headers=h)
    await api.post(f"/proposals/{reverted}/revert", json={}, headers=h)
    rejected = await _propose(api, [{"task_id": ids["목차"], "action": "postpone"}], "거절할 안")
    await api.post(f"/proposals/{rejected}/reject", json={}, headers=h)
    approved = await _propose(api, [{"task_id": ids["자료 조사"], "action": "set_minutes", "new_est_minutes": 60}], "줄이기")
    await api.post(f"/proposals/{approved}/approve", json={}, headers=h)
    pending = await _propose(api, [{"task_id": ids["목차"], "action": "postpone"}], "대기")
    return {"reverted": reverted, "rejected": rejected, "approved": approved, "pending": pending}


async def test_lists_newest_first_with_logs_and_titles(api, ids, history):
    res = await _list(api)
    assert res.status_code == 200
    items = res.json()
    assert [i["id"] for i in items] == [history["pending"], history["approved"], history["rejected"], history["reverted"]]
    by = {i["id"]: i for i in items}

    rev = by[history["reverted"]]
    assert rev["status"] == "reverted" and rev["reason"] == "다음 주로"
    assert [(log["kind"], log["field"], log["before"], log["after"]) for log in rev["logs"]] == [
        ("apply", "week_start", W, NEXT), ("revert", "week_start", NEXT, W)]
    assert rev["tasks"] == [{"id": ids["발표 초안"], "title": "발표 초안"}]
    assert rev["decided_at"].endswith("Z") and rev["created_at"].endswith("Z")

    appr = by[history["approved"]]
    assert [(log["kind"], log["field"], log["before"], log["after"]) for log in appr["logs"]] == [
        ("apply", "est_minutes", 90, 60)]

    for key in ("rejected", "pending"):
        assert by[history[key]]["logs"] == []
        assert by[history[key]]["tasks"] == [{"id": ids["목차"], "title": "목차"}]
    assert by[history["pending"]]["decided_at"] is None
    assert set(items[0]) == {"id", "status", "week_start", "reason", "changes", "created_at", "decided_at", "logs", "tasks", "can_revert"}


async def test_status_filter_and_limit(api, history):
    assert [i["id"] for i in (await _list(api, "?status=approved")).json()] == [history["approved"]]
    assert [i["id"] for i in (await _list(api, "?status=reverted")).json()] == [history["reverted"]]
    assert [i["id"] for i in (await _list(api, "?limit=2")).json()] == [history["pending"], history["approved"]]
    for q in ("?status=done", "?limit=0", "?limit=101"):
        assert (await _list(api, q)).status_code == 422, q


async def test_other_user_sees_nothing(api, history):
    assert (await _list(api, uid=USER_B)).json() == []


async def test_archived_task_title_still_shown(api, ids, history):
    await api.post(f"/tasks/{ids['자료 조사']}/archive", json={}, headers=auth(USER_A))
    item = next(i for i in (await _list(api)).json() if i["id"] == history["approved"])
    assert item["tasks"] == [{"id": ids["자료 조사"], "title": "자료 조사"}]


def _can(items, pid):
    return next(i for i in items if i["id"] == pid)["can_revert"]


async def test_can_revert_only_latest_unchanged_approval(api, ids, history):
    items = (await _list(api)).json()
    assert {k: _can(items, pid) for k, pid in history.items()} == {
        "reverted": False, "rejected": False, "approved": True, "pending": False}

    # 다른 조정안을 승인하면 계획 버전이 바뀌어 이전 승인은 되돌릴 수 없다
    newer = await _propose(api, [{"task_id": ids["발표 초안"], "action": "set_minutes", "new_est_minutes": 30}])
    await api.post(f"/proposals/{newer}/approve", json={}, headers=auth(USER_A))
    items = (await _list(api)).json()
    assert (_can(items, history["approved"]), _can(items, newer)) == (False, True)
    assert (await api.post(f"/proposals/{history['approved']}/revert", json={}, headers=auth(USER_A))).status_code == 409


async def test_can_revert_false_when_changed_task_archived(api, ids):
    """주 미배정(postponed) 작업 보관은 계획 버전을 올리지 않지만, 되돌리기는 409이므로 false다."""
    pid = await _propose(api, [{"task_id": ids["목차"], "action": "postpone"}])
    await api.post(f"/proposals/{pid}/approve", json={}, headers=auth(USER_A))
    assert _can((await _list(api)).json(), pid) is True
    await api.post(f"/tasks/{ids['목차']}/archive", json={}, headers=auth(USER_A))
    assert _can((await _list(api)).json(), pid) is False
    res = await api.post(f"/proposals/{pid}/revert", json={}, headers=auth(USER_A))
    assert res.status_code == 409 and res.json() == {"detail": "보관한 작업이에요. 먼저 복원해 주세요."}
