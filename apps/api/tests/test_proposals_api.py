"""재계획 — S-03 '팀이 같은 결론을 내는지 확인할 시나리오'와 api-spec 예시."""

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


async def _pv(session_factory) -> int:
    async with session_factory() as s:
        return (await s.get(User, USER_A)).plan_version


@pytest.fixture
async def scenario(api):
    """시작 조건: 이번 주 480분 확정, 자료 조사 90분 + 다른 작업 210분(120+90).
    사용자: '자료 조사는 절반 했고 이번 주엔 4시간밖에 못 써' → 50% 기록, 240분 기록."""
    h = auth(USER_A)
    await api.post("/semesters", json=FALL, headers=h)
    goal = {"title": "포트폴리오", "tasks": [
        {"title": "자료 조사", "est_minutes": 90, "done_criteria": "c", "week_start": W},
        {"title": "기능 구현", "est_minutes": 120, "done_criteria": "c", "week_start": W},
        {"title": "발표 초안", "est_minutes": 90, "done_criteria": "c", "week_start": W},
    ]}
    gid = (await api.post("/goals", json=goal, headers=h)).json()["id"]
    ids = {t["title"]: t["id"] for t in (await api.get(f"/goals/{gid}/roadmap", headers=h)).json()["unassigned_tasks"]}
    await api.put("/availability", json={"week_start": W, "available_minutes": 480, "source": "user"}, headers=h)
    await api.post(f"/tasks/{ids['자료 조사']}/progress", json={"status": "partial", "percent": 50}, headers=h)
    await api.put("/availability", json={"week_start": W, "available_minutes": 240, "source": "chat"}, headers=h)
    return ids


async def _propose(api, changes, week=W, uid=USER_A):
    return await api.post("/proposals", json={"week_start": week, "reason": "이번 주 가용 시간이 4시간으로 줄어 배정 한도를 63분 초과함",
                                               "changes": changes}, headers=auth(uid))


async def _load(api):
    return (await api.get("/load", params={"week_start": W}, headers=auth(USER_A))).json()


async def test_create_proposal_impact_matches_spec(api, scenario, session_factory):
    pv = await _pv(session_factory)
    res = await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])
    assert res.status_code == 201
    p = res.json()
    assert p["status"] == "pending" and p["week_start"] == W and p["base_plan_version"] == pv
    assert p["changes"] == [{"task_id": scenario["발표 초안"], "action": "postpone"}]
    assert p["impact"] == {
        "current": {"available_minutes": 240, "usable_minutes": 192, "remaining_minutes": 255, "overload_minutes": 63,
                    "over_available_minutes": 15, "load_status": "needs_adjustment", "feasible": False},
        "after_proposal": {"available_minutes": 240, "usable_minutes": 192, "remaining_minutes": 165, "overload_minutes": 0,
                           "over_available_minutes": 0, "load_status": "within", "feasible": True},
    }
    # pending 동안 작업은 그대로
    assert (await api.get(f"/tasks/{scenario['발표 초안']}", headers=auth(USER_A))).json()["week_start"] == W
    assert await _pv(session_factory) == pv
    assert (await api.get(f"/proposals/{p['id']}", headers=auth(USER_A))).json() == p


async def test_reject_keeps_everything(api, scenario):
    """[거절]: 조사 50%, 이번 주 4시간, 기존 배정 유지. 255분·조정 필요도 유지."""
    pid = (await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])).json()["id"]
    res = await api.post(f"/proposals/{pid}/reject", json={}, headers=auth(USER_A))
    assert res.status_code == 200 and res.json() == {"id": pid, "status": "rejected"}
    load = await _load(api)
    assert (load["available_minutes"], load["remaining_minutes"], load["load_status"]) == (240, 255, "needs_adjustment")
    assert (await api.get(f"/tasks/{scenario['자료 조사']}", headers=auth(USER_A))).json()["progress_percent"] == 50
    assert (await api.get(f"/proposals/{pid}/logs", headers=auth(USER_A))).json() == []


async def test_approve_applies_and_logs(api, scenario, session_factory):
    """[승인]: 90분 미착수 작업을 미루면 잔여 165분. 조사 50%와 4시간 유지."""
    tid = scenario["발표 초안"]
    pid = (await _propose(api, [{"task_id": tid, "action": "postpone"}])).json()["id"]
    pv = await _pv(session_factory)
    res = await api.post(f"/proposals/{pid}/approve", json={}, headers=auth(USER_A))
    assert res.status_code == 200 and res.json() == {"id": pid, "status": "approved"}
    assert await _pv(session_factory) == pv + 1

    task = (await api.get(f"/tasks/{tid}", headers=auth(USER_A))).json()
    assert (task["status"], task["week_start"]) == ("postponed", None)
    load = await _load(api)
    assert (load["available_minutes"], load["remaining_minutes"], load["load_status"]) == (240, 165, "within")
    assert (await api.get(f"/tasks/{scenario['자료 조사']}", headers=auth(USER_A))).json()["progress_percent"] == 50

    logs = (await api.get(f"/proposals/{pid}/logs", headers=auth(USER_A))).json()
    assert all(log["created_at"].endswith("Z") for log in logs)
    assert [{k: v for k, v in log.items() if k not in ("id", "created_at")} for log in logs] == [
        {"proposal_id": pid, "kind": "apply", "task_id": tid, "field": "status", "before": "todo", "after": "postponed"},
        {"proposal_id": pid, "kind": "apply", "task_id": tid, "field": "week_start", "before": W, "after": None},
    ]


async def test_approve_after_availability_change_conflicts(api, scenario):
    """승인 전 다른 화면에서 가용 시간을 5시간으로 변경 → 버전 충돌, 새 배정 미적용."""
    pid = (await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])).json()["id"]
    await api.put("/availability", json={"week_start": W, "available_minutes": 300, "source": "user"}, headers=auth(USER_A))
    res = await api.post(f"/proposals/{pid}/approve", headers=auth(USER_A))
    assert res.status_code == 409 and res.json() == {"detail": "계획이 바뀌어 새 조정안이 필요해요."}
    assert (await api.get(f"/tasks/{scenario['발표 초안']}", headers=auth(USER_A))).json()["week_start"] == W
    assert (await _load(api))["available_minutes"] == 300
    assert (await api.get(f"/proposals/{pid}", headers=auth(USER_A))).json()["status"] == "pending"


async def test_reject_then_undo_availability(api, scenario):
    """[거절] 후 가용 시간 [실행 취소] → 이번 주만 8시간으로 복원, 조사 50%·배정 유지."""
    pid = (await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])).json()["id"]
    await api.post(f"/proposals/{pid}/reject", headers=auth(USER_A))
    await api.post(f"/availability/{W}/undo", headers=auth(USER_A))
    load = await _load(api)
    assert (load["available_minutes"], load["remaining_minutes"], load["load_status"]) == (480, 255, "within")


async def test_progress_after_proposal_conflicts(api, scenario):
    pid = (await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])).json()["id"]
    await api.post(f"/tasks/{scenario['기능 구현']}/progress", json={"status": "partial", "percent": 10}, headers=auth(USER_A))
    assert (await api.post(f"/proposals/{pid}/approve", headers=auth(USER_A))).status_code == 409


async def test_resend_and_cross_decisions(api, scenario, session_factory):
    a = (await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])).json()["id"]
    await api.post(f"/proposals/{a}/approve", headers=auth(USER_A))
    pv = await _pv(session_factory)
    again = await api.post(f"/proposals/{a}/approve", headers=auth(USER_A))
    assert again.status_code == 200 and again.json() == {"id": a, "status": "approved"}
    assert await _pv(session_factory) == pv  # 재전송은 한 번만 반영
    assert len((await api.get(f"/proposals/{a}/logs", headers=auth(USER_A))).json()) == 2
    res = await api.post(f"/proposals/{a}/reject", headers=auth(USER_A))
    assert res.status_code == 409 and res.json() == {"detail": "이미 처리한 조정안입니다."}

    b = (await _propose(api, [{"task_id": scenario["기능 구현"], "action": "set_minutes", "new_est_minutes": 60}])).json()["id"]
    await api.post(f"/proposals/{b}/reject", headers=auth(USER_A))
    assert (await api.post(f"/proposals/{b}/reject", headers=auth(USER_A))).json() == {"id": b, "status": "rejected"}
    assert (await api.post(f"/proposals/{b}/approve", headers=auth(USER_A))).status_code == 409


async def test_set_minutes_and_assign_week(api, scenario):
    h = auth(USER_A)
    res = await _propose(api, [
        {"task_id": scenario["기능 구현"], "action": "set_minutes", "new_est_minutes": 60},
        {"task_id": scenario["발표 초안"], "action": "assign_week", "week_start": NEXT},
    ])
    p = res.json()
    assert p["impact"]["after_proposal"]["remaining_minutes"] == 45 + 60
    await api.post(f"/proposals/{p['id']}/approve", headers=h)
    assert (await api.get(f"/tasks/{scenario['기능 구현']}", headers=h)).json()["est_minutes"] == 60
    assert (await api.get(f"/tasks/{scenario['발표 초안']}", headers=h)).json()["week_start"] == NEXT
    fields = [(log["field"], log["before"], log["after"]) for log in (await api.get(f"/proposals/{p['id']}/logs", headers=h)).json()]
    assert fields == [("est_minutes", 120, 60), ("week_start", W, NEXT)]


async def test_reassign_postponed_partial_returns_to_partial(api, scenario):
    """미룬 작업(진행률 50%)을 다음 주에 재배정하면 partial로 복귀. 영향 계산에도 반영."""
    h = auth(USER_A)
    tid = scenario["자료 조사"]
    await api.post(f"/tasks/{tid}/progress", json={"status": "postponed"}, headers=h)
    p = (await _propose(api, [{"task_id": tid, "action": "assign_week", "week_start": NEXT}], week=NEXT)).json()
    assert p["impact"]["current"]["remaining_minutes"] == 0
    assert p["impact"]["after_proposal"]["remaining_minutes"] == 45
    await api.post(f"/proposals/{p['id']}/approve", headers=h)
    t = (await api.get(f"/tasks/{tid}", headers=h)).json()
    assert (t["status"], t["progress_percent"], t["week_start"]) == ("partial", 50, NEXT)


async def test_postpone_then_assign_in_one_proposal(api, scenario):
    """목적 주차까지 한 번에 승인: 미루기 + 다음 주 배정을 한 트랜잭션에."""
    h = auth(USER_A)
    tid = scenario["발표 초안"]
    p = (await _propose(api, [{"task_id": tid, "action": "postpone"},
                              {"task_id": tid, "action": "assign_week", "week_start": NEXT}])).json()
    await api.post(f"/proposals/{p['id']}/approve", headers=h)
    t = (await api.get(f"/tasks/{tid}", headers=h)).json()
    assert (t["status"], t["week_start"]) == ("todo", NEXT)


@pytest.mark.parametrize(
    "changes",
    [
        [],
        [{"task_id": 1, "action": "delete"}],
        [{"task_id": 1, "action": "set_minutes"}],
        [{"task_id": 1, "action": "assign_week"}],
        [{"task_id": 1, "action": "assign_week", "week_start": "2026-12-02"}],  # 수요일
        [{"task_id": 1, "action": "postpone", "new_est_minutes": 30}],
        [{"task_id": 1, "action": "set_minutes", "new_est_minutes": -1}],
        [{"task_id": 1, "action": "postpone", "deadline": "2026-12-31"}],  # 마감 변경은 미지원
    ],
)
async def test_invalid_changes_422(api, scenario, changes):
    assert (await _propose(api, changes)).status_code == 422


async def test_missing_reason_or_bad_week_422(api, scenario):
    tid = scenario["발표 초안"]
    assert (await api.post("/proposals", json={"week_start": W, "changes": [{"task_id": tid, "action": "postpone"}]},
                           headers=auth(USER_A))).status_code == 422
    assert (await _propose(api, [{"task_id": tid, "action": "postpone"}], week="2026-11-25")).status_code == 422


async def test_done_task_cannot_be_adjusted_409(api, scenario):
    tid = scenario["기능 구현"]
    await api.post(f"/tasks/{tid}/progress", json={"status": "done"}, headers=auth(USER_A))
    assert (await _propose(api, [{"task_id": tid, "action": "postpone"}])).status_code == 409


async def test_isolation(api, scenario):
    # 다른 사용자의 작업을 조정안에 넣으면 404
    res = await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}], uid=USER_B)
    assert res.status_code == 404
    pid = (await _propose(api, [{"task_id": scenario["발표 초안"], "action": "postpone"}])).json()["id"]
    for method, path in (("get", f"/proposals/{pid}"), ("post", f"/proposals/{pid}/approve"),
                         ("post", f"/proposals/{pid}/reject"), ("get", f"/proposals/{pid}/logs")):
        res = await getattr(api, method)(path, headers=auth(USER_B))
        assert res.status_code == 404 and res.json() == {"detail": "조정안을 찾을 수 없습니다."}
    assert (await api.get(f"/proposals/{pid}", headers=auth(USER_A))).json()["status"] == "pending"


async def test_requires_auth(api):
    assert (await api.post("/proposals", json={})).status_code == 401
    assert (await api.get("/proposals/1")).status_code == 401
    assert (await api.post("/proposals/1/approve")).status_code == 401
