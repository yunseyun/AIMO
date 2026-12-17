from datetime import date

import pytest

from app.services import goal_service, progress_service, review_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

FALL = {"name": "2026-2", "start_date": "2026-09-02", "end_date": "2026-12-20"}  # 수요일 시작
ZERO = {"completed_task_count": 0, "partial_task_count": 0, "postponed_task_count": 0,
        "skipped_task_count": 0, "completed_est_minutes": 0}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service, review_service):
        monkeypatch.setattr(mod, "today_kst", lambda: date(2026, 11, 25))


async def _goal(api, title, n_milestones=1):
    body = {"title": title, "completion_criteria": "완료",
            "milestones": [{"title": f"{title}-m{i}", "month_index": i + 1, "completion_criteria": "c"}
                           for i in range(n_milestones)],
            "tasks": [{"title": f"{title}-{t}", "est_minutes": m, "done_criteria": "d", "milestone_index": 0}
                      for t, m in (("a", 90), ("b", 60))]}
    gid = (await api.post("/goals", json=body, headers=auth(USER_A))).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=auth(USER_A))).json()
    tasks = {t["title"]: t["id"] for m in rm["milestones"] for t in m["tasks"]}
    return gid, [m["id"] for m in rm["milestones"]], tasks


def _rec(api, tid, body):
    return api.post(f"/tasks/{tid}/progress", json=body, headers=auth(USER_A))


def _get(api, query="", uid=USER_A):
    return api.get(f"/reviews/semester{query}", headers=auth(uid))


@pytest.fixture
async def semester(api):
    res = await api.post("/semesters", json=FALL, headers=auth(USER_A))
    await api.get("/me", headers=auth(USER_B))
    return res.json()


async def test_totals_weekly_series_and_completion(api, semester):
    gid, ms, t = await _goal(api, "포트폴리오", n_milestones=2)
    gid2, ms2, t2 = await _goal(api, "토익")
    gid3, _, t3 = await _goal(api, "보관할 목표")

    await _rec(api, t["포트폴리오-a"], {"status": "partial", "percent": 40, "performed_on": "2026-11-17"})
    await _rec(api, t["포트폴리오-a"], {"status": "done", "performed_on": "2026-11-24"})  # 학기 합계는 최신(done)
    await _rec(api, t["포트폴리오-b"], {"status": "postponed", "performed_on": "2026-09-03"})
    await _rec(api, t2["토익-a"], {"status": "skipped", "performed_on": "2026-09-01"})  # 학기 시작 전날: 제외
    await _rec(api, t3["보관할 목표-a"], {"status": "done", "performed_on": "2026-11-18"})  # 기록은 보관해도 남음

    await api.post(f"/milestones/{ms[0]}/complete", headers=auth(USER_A))
    await api.post(f"/goals/{gid2}/complete", headers=auth(USER_A))
    await api.post(f"/goals/{gid3}/archive", headers=auth(USER_A))

    res = await _get(api)
    assert res.status_code == 200
    r = res.json()
    assert r["semester"] == semester
    assert r["counted_until"] == "2026-11-25"
    assert r["metrics"] == {"completed_task_count": 2, "partial_task_count": 0, "postponed_task_count": 1,
                            "skipped_task_count": 0, "completed_est_minutes": 180}
    assert r["goals"] == {"total": 2, "completed": 1}  # 보관한 목표 제외
    assert r["milestones"] == {"total": 3, "completed": 1}
    assert sorted(ref["task_id"] for ref in r["references"]) == sorted(
        [t["포트폴리오-a"], t["포트폴리오-b"], t3["보관할 목표-a"]])

    weeks = {w["week_start"]: w["metrics"] for w in r["weekly"]}
    assert r["weekly"][0]["week_start"] == "2026-08-31"  # 학기 시작일이 속한 주의 월요일
    assert r["weekly"][-1]["week_start"] == "2026-11-23"
    assert len(r["weekly"]) == 13
    assert weeks["2026-08-31"]["postponed_task_count"] == 1 and weeks["2026-08-31"]["skipped_task_count"] == 0
    assert weeks["2026-11-16"]["partial_task_count"] == 1 and weeks["2026-11-16"]["completed_task_count"] == 1
    assert weeks["2026-11-23"]["completed_task_count"] == 1 and weeks["2026-11-23"]["completed_est_minutes"] == 90
    assert weeks["2026-10-05"] == ZERO


async def test_semester_id_and_isolation(api, semester):
    assert (await _get(api, f"?semester_id={semester['id']}")).json()["semester"]["id"] == semester["id"]
    for res in (await _get(api, f"?semester_id={semester['id']}", uid=USER_B), await _get(api, uid=USER_B),
                await _get(api, "?semester_id=9999")):
        assert res.status_code == 404
        assert res.json() == {"detail": "학기를 찾을 수 없습니다."}
    assert (await _get(api, "?semester_id=abc")).status_code == 422


async def test_not_started_semester_is_empty(api, semester):
    spring = (await api.post("/semesters", json={"name": "2027-1", "start_date": "2027-03-02",
                                                 "end_date": "2027-06-20"}, headers=auth(USER_A))).json()
    r = (await _get(api, f"?semester_id={spring['id']}")).json()
    assert (r["counted_until"], r["weekly"], r["references"]) == (None, [], [])
    assert r["metrics"] == ZERO and r["goals"] == {"total": 0, "completed": 0}


async def test_read_only_no_reward(api, semester):
    _, _, t = await _goal(api, "포트폴리오")
    await _rec(api, t["포트폴리오-a"], {"status": "done", "performed_on": "2026-11-24"})
    before = (await api.get("/rewards", headers=auth(USER_A))).json()
    first = (await _get(api)).json()
    assert (await _get(api)).json() == first
    assert (await api.get("/rewards", headers=auth(USER_A))).json() == before
