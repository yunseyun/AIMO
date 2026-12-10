from datetime import date

import pytest

from app.models import User
from app.services import goal_service, progress_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

WEEK = "2026-11-23"
TODAY = date(2026, 11, 25)
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service):
        monkeypatch.setattr(mod, "today_kst", lambda: TODAY)


@pytest.fixture
async def tasks(api):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    goal = {"title": "포트폴리오", "tasks": [
        {"title": "유사 서비스 조사", "est_minutes": 90, "done_criteria": "비교표 작성", "week_start": WEEK},
        {"title": "기능 구현", "est_minutes": 120, "done_criteria": "데모", "week_start": WEEK},
    ]}
    gid = (await api.post("/goals", json=goal, headers=auth(USER_A))).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=auth(USER_A))).json()
    return {t["title"]: t["id"] for t in rm["unassigned_tasks"]}


async def _pv(session_factory) -> int:
    async with session_factory() as s:
        return (await s.get(User, USER_A)).plan_version


def _rec(api, tid, body, uid=USER_A):
    return api.post(f"/tasks/{tid}/progress", json=body, headers=auth(uid))


async def test_partial_record_matches_spec(api, tasks, session_factory):
    tid = tasks["유사 서비스 조사"]
    pv = await _pv(session_factory)
    body = {"status": "partial", "percent": 50, "note": "조사 자료의 절반을 정리함", "reason": "",
            "actual_minutes": None, "performed_on": WEEK}
    res = await _rec(api, tid, body)
    assert res.status_code == 201
    out = res.json()
    assert out["task"] == {"id": tid, "goal_id": out["task"]["goal_id"], "milestone_id": None,
                           "title": "유사 서비스 조사", "est_minutes": 90, "done_criteria": "비교표 작성",
                           "week_start": WEEK, "status": "partial", "progress_percent": 50, "archived_at": None}
    assert await _pv(session_factory) == pv + 1

    hist = (await api.get(f"/tasks/{tid}/progress", headers=auth(USER_A))).json()
    assert len(hist) == 1
    e = hist[0]
    assert e["id"] == out["event_id"]
    assert {k: e[k] for k in ("task_id", "status", "percent", "note", "reason", "actual_minutes",
                              "performed_on", "corrects_event_id")} == {
        "task_id": tid, "status": "partial", "percent": 50, "note": "조사 자료의 절반을 정리함", "reason": "",
        "actual_minutes": None, "performed_on": WEEK, "corrects_event_id": None}
    assert e["recorded_at"]


async def test_partial_changes_load(api, tasks):
    await api.put("/availability", json={"week_start": WEEK, "available_minutes": 480, "source": "user"}, headers=auth(USER_A))
    await _rec(api, tasks["유사 서비스 조사"], {"status": "partial", "percent": 50})
    load = (await api.get("/load", params={"week_start": WEEK}, headers=auth(USER_A))).json()
    assert load["remaining_minutes"] == 45 + 120


async def test_done_defaults_to_100_and_performed_on_today(api, tasks):
    tid = tasks["기능 구현"]
    out = (await _rec(api, tid, {"status": "done"})).json()
    assert (out["task"]["status"], out["task"]["progress_percent"]) == ("done", 100)
    assert (await api.get(f"/tasks/{tid}/progress", headers=auth(USER_A))).json()[0]["performed_on"] == "2026-11-25"


async def test_postponed_clears_week_keeps_progress(api, tasks):
    tid = tasks["유사 서비스 조사"]
    await _rec(api, tid, {"status": "partial", "percent": 30})
    out = (await _rec(api, tid, {"status": "postponed", "reason": "팀플 일정"})).json()
    assert (out["task"]["status"], out["task"]["progress_percent"], out["task"]["week_start"]) == ("postponed", 30, None)
    unassigned = (await api.get("/tasks", params={"unassigned": "true"}, headers=auth(USER_A))).json()
    assert [t["id"] for t in unassigned] == [tid]


async def test_skipped_keeps_progress_and_leaves_load(api, tasks):
    tid = tasks["기능 구현"]
    out = (await _rec(api, tid, {"status": "skipped"})).json()
    assert (out["task"]["status"], out["task"]["progress_percent"], out["task"]["week_start"]) == ("skipped", 0, WEEK)
    assert (await api.get("/load", params={"week_start": WEEK}, headers=auth(USER_A))).json()["remaining_minutes"] == 90


@pytest.mark.parametrize(
    "body",
    [
        {"status": "partial"},  # percent 누락
        {"status": "partial", "percent": 0},
        {"status": "partial", "percent": 100},
        {"status": "done", "percent": 80},
        {"status": "postponed", "percent": 50},
        {"status": "todo"},
        {"status": "finished"},
        {"status": "done", "actual_minutes": -5},
        {"status": "done", "performed_on": "어제"},
        {"status": "done", "unknown": 1},
    ],
)
async def test_invalid_record_422(api, tasks, body, session_factory):
    tid = tasks["기능 구현"]
    pv = await _pv(session_factory)
    res = await _rec(api, tid, body)
    assert res.status_code == 422 and isinstance(res.json()["detail"], str)
    assert (await api.get(f"/tasks/{tid}/progress", headers=auth(USER_A))).json() == []
    assert await _pv(session_factory) == pv


async def test_correction_and_undo_spec_flow(api, tasks):
    """기록 50% → '70%였어' 정정 → [실행 취소] → 50% 복원. 원래 이벤트는 보존."""
    tid = tasks["유사 서비스 조사"]
    e5 = (await _rec(api, tid, {"status": "partial", "percent": 50, "performed_on": "2026-11-24"})).json()["event_id"]

    res = await api.post(f"/tasks/{tid}/progress/{e5}/corrections",
                         json={"status": "partial", "percent": 70, "note": "사용자가 진행률을 70%로 정정"}, headers=auth(USER_A))
    assert res.status_code == 201
    e6 = res.json()["event_id"]
    assert res.json()["task"]["progress_percent"] == 70

    res = await api.post(f"/tasks/{tid}/progress/{e6}/undo", json={}, headers=auth(USER_A))
    assert res.status_code == 201
    e7 = res.json()["event_id"]
    assert (res.json()["task"]["status"], res.json()["task"]["progress_percent"]) == ("partial", 50)

    hist = (await api.get(f"/tasks/{tid}/progress", headers=auth(USER_A))).json()
    assert [(h["id"], h["percent"], h["corrects_event_id"], h["performed_on"]) for h in hist] == [
        (e5, 50, None, "2026-11-24"), (e6, 70, e5, "2026-11-24"), (e7, 50, e6, "2026-11-24"),
    ]


async def test_correct_done_to_half(api, tasks):
    """'완료가 아니라 절반이었어'."""
    tid = tasks["기능 구현"]
    e = (await _rec(api, tid, {"status": "done"})).json()["event_id"]
    out = (await api.post(f"/tasks/{tid}/progress/{e}/corrections", json={"status": "partial", "percent": 50},
                          headers=auth(USER_A))).json()
    assert (out["task"]["status"], out["task"]["progress_percent"]) == ("partial", 50)


async def test_correct_postponed_restores_week(api, tasks):
    tid = tasks["기능 구현"]
    e = (await _rec(api, tid, {"status": "postponed"})).json()["event_id"]
    out = (await api.post(f"/tasks/{tid}/progress/{e}/corrections", json={"status": "done"}, headers=auth(USER_A))).json()
    assert (out["task"]["status"], out["task"]["week_start"]) == ("done", WEEK)


async def test_undo_first_record_back_to_todo(api, tasks, session_factory):
    tid = tasks["기능 구현"]
    e = (await _rec(api, tid, {"status": "done"})).json()["event_id"]
    pv = await _pv(session_factory)
    out = (await api.post(f"/tasks/{tid}/progress/{e}/undo", headers=auth(USER_A))).json()
    assert (out["task"]["status"], out["task"]["progress_percent"]) == ("todo", 0)
    assert await _pv(session_factory) == pv + 1


async def test_only_latest_event_can_be_corrected_or_undone(api, tasks):
    tid = tasks["유사 서비스 조사"]
    e1 = (await _rec(api, tid, {"status": "partial", "percent": 30})).json()["event_id"]
    e2 = (await _rec(api, tid, {"status": "partial", "percent": 60})).json()["event_id"]
    for path, body in ((f"/tasks/{tid}/progress/{e1}/undo", {}),
                       (f"/tasks/{tid}/progress/{e1}/corrections", {"status": "done"})):
        res = await api.post(path, json=body, headers=auth(USER_A))
        assert res.status_code == 409
    # 이미 취소된(대체된) 이벤트도 409
    await api.post(f"/tasks/{tid}/progress/{e2}/undo", headers=auth(USER_A))
    assert (await api.post(f"/tasks/{tid}/progress/{e2}/undo", headers=auth(USER_A))).status_code == 409


async def test_event_of_other_task_404(api, tasks):
    a, b = tasks["유사 서비스 조사"], tasks["기능 구현"]
    e = (await _rec(api, a, {"status": "done"})).json()["event_id"]
    res = await api.post(f"/tasks/{b}/progress/{e}/undo", headers=auth(USER_A))
    assert res.status_code == 404 and res.json() == {"detail": "실행 기록을 찾을 수 없습니다."}


async def test_other_user_cannot_touch_progress(api, tasks):
    tid = tasks["기능 구현"]
    e = (await _rec(api, tid, {"status": "done"})).json()["event_id"]
    assert (await _rec(api, tid, {"status": "skipped"}, uid=USER_B)).status_code == 404
    assert (await api.get(f"/tasks/{tid}/progress", headers=auth(USER_B))).status_code == 404
    assert (await api.post(f"/tasks/{tid}/progress/{e}/undo", headers=auth(USER_B))).status_code == 404
    assert (await api.get(f"/tasks/{tid}", headers=auth(USER_A))).json()["status"] == "done"


async def test_correction_rejects_performed_on(api, tasks):
    tid = tasks["기능 구현"]
    e = (await _rec(api, tid, {"status": "done"})).json()["event_id"]
    res = await api.post(f"/tasks/{tid}/progress/{e}/corrections",
                         json={"status": "done", "performed_on": "2026-11-20"}, headers=auth(USER_A))
    assert res.status_code == 422


async def test_repeated_same_report_changes_state_once(api, tasks, session_factory):
    tid = tasks["기능 구현"]
    await _rec(api, tid, {"status": "done"})
    pv = await _pv(session_factory)
    await _rec(api, tid, {"status": "done"})
    assert await _pv(session_factory) == pv  # 상태가 그대로면 계획 버전도 그대로


async def test_requires_auth(api):
    assert (await api.post("/tasks/1/progress", json={"status": "done"})).status_code == 401
    assert (await api.get("/tasks/1/progress")).status_code == 401
    assert (await api.post("/tasks/1/progress/1/undo")).status_code == 401
