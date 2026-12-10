"""재계획 되돌리기 (S-03 12번, 시나리오 표 '승인 후 [재계획 되돌리기]')."""

from datetime import date

import pytest

from app.models import User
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
        {"title": "자료 조사", "est_minutes": 90, "done_criteria": "c", "week_start": W},
        {"title": "발표 초안", "est_minutes": 90, "done_criteria": "c", "week_start": W},
    ]}
    gid = (await api.post("/goals", json=goal, headers=h)).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=h)).json()
    return {t["title"]: t["id"] for t in rm["unassigned_tasks"]}


async def _approved(api, changes):
    p = (await api.post("/proposals", json={"week_start": W, "reason": "r", "changes": changes},
                        headers=auth(USER_A))).json()
    assert (await api.post(f"/proposals/{p['id']}/approve", json={}, headers=auth(USER_A))).status_code == 200
    return p["id"]


def _revert(api, pid, uid=USER_A):
    return api.post(f"/proposals/{pid}/revert", json={}, headers=auth(uid))


async def _task(api, tid):
    return (await api.get(f"/tasks/{tid}", headers=auth(USER_A))).json()


async def _pv(session_factory) -> int:
    async with session_factory() as s:
        return (await s.get(User, USER_A)).plan_version


async def test_revert_restores_moved_task_only(api, ids, session_factory):
    tid = ids["발표 초안"]
    pid = await _approved(api, [{"task_id": tid, "action": "postpone"}, {"task_id": tid, "action": "assign_week",
                                                                       "week_start": NEXT}])
    assert ((await _task(api, tid))["status"], (await _task(api, tid))["week_start"]) == ("todo", NEXT)
    pv = await _pv(session_factory)

    res = await _revert(api, pid)
    assert res.status_code == 200 and res.json() == {"id": pid, "status": "reverted"}
    t = await _task(api, tid)
    assert (t["status"], t["week_start"]) == ("todo", W)
    assert (await _task(api, ids["자료 조사"]))["week_start"] == W
    assert await _pv(session_factory) == pv + 1
    assert (await api.get(f"/proposals/{pid}", headers=auth(USER_A))).json()["status"] == "reverted"

    logs = (await api.get(f"/proposals/{pid}/logs", headers=auth(USER_A))).json()
    applied = [(log["field"], log["before"], log["after"]) for log in logs if log["kind"] == "apply"]
    reverted = [(log["field"], log["before"], log["after"]) for log in logs if log["kind"] == "revert"]
    assert reverted == [(f, a, b) for f, b, a in reversed(applied)]


async def test_revert_set_minutes(api, ids):
    tid = ids["자료 조사"]
    pid = await _approved(api, [{"task_id": tid, "action": "set_minutes", "new_est_minutes": 30}])
    await _revert(api, pid)
    assert (await _task(api, tid))["est_minutes"] == 90


async def test_revert_after_later_change_409(api, ids):
    """승인 이후 진행률 등 계획 버전이 바뀌었다면 복원을 거부한다."""
    pid = await _approved(api, [{"task_id": ids["발표 초안"], "action": "postpone"}])
    await api.post(f"/tasks/{ids['자료 조사']}/progress", json={"status": "partial", "percent": 30}, headers=auth(USER_A))
    res = await _revert(api, pid)
    assert res.status_code == 409
    assert res.json() == {"detail": "승인 이후 계획이 바뀌어 되돌릴 수 없어요. 최신 계획을 확인해 주세요."}
    assert (await _task(api, ids["발표 초안"]))["status"] == "postponed"
    assert (await api.get(f"/proposals/{pid}", headers=auth(USER_A))).json()["status"] == "approved"


async def test_revert_twice_returns_first_result(api, ids, session_factory):
    pid = await _approved(api, [{"task_id": ids["발표 초안"], "action": "postpone"}])
    await _revert(api, pid)
    pv = await _pv(session_factory)
    again = await _revert(api, pid)
    assert again.status_code == 200 and again.json()["status"] == "reverted"
    assert await _pv(session_factory) == pv
    logs = (await api.get(f"/proposals/{pid}/logs", headers=auth(USER_A))).json()
    assert len([log for log in logs if log["kind"] == "revert"]) == 2  # status·week_start 한 번씩


async def test_revert_pending_or_rejected_409(api, ids):
    p = (await api.post("/proposals", json={"week_start": W, "reason": "r",
                                            "changes": [{"task_id": ids["발표 초안"], "action": "postpone"}]},
                        headers=auth(USER_A))).json()
    res = await _revert(api, p["id"])
    assert res.status_code == 409 and res.json() == {"detail": "승인된 조정안만 되돌릴 수 있어요."}
    await api.post(f"/proposals/{p['id']}/reject", json={}, headers=auth(USER_A))
    assert (await _revert(api, p["id"])).status_code == 409


async def test_reverted_cannot_be_approved_again(api, ids):
    pid = await _approved(api, [{"task_id": ids["발표 초안"], "action": "postpone"}])
    await _revert(api, pid)
    res = await api.post(f"/proposals/{pid}/approve", json={}, headers=auth(USER_A))
    assert res.status_code == 409


async def test_revert_other_user_404(api, ids):
    pid = await _approved(api, [{"task_id": ids["발표 초안"], "action": "postpone"}])
    assert (await _revert(api, pid, USER_B)).status_code == 404
    assert (await _revert(api, 9999)).status_code == 404
    assert (await api.post(f"/proposals/{pid}/revert", json={})).status_code == 401
