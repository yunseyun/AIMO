from datetime import date

import pytest

from app.schemas.review import NarrativeIn
from app.services import goal_service, progress_service, review_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

WEEK = "2026-11-23"
NEXT = "2026-11-30"
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service):
        monkeypatch.setattr(mod, "today_kst", lambda: date(2026, 11, 25))


@pytest.fixture
async def tasks(api):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    await api.get("/me", headers=auth(USER_B))
    body = {"title": "포트폴리오", "tasks": [
        {"title": t, "est_minutes": m, "done_criteria": "완료", "week_start": WEEK}
        for t, m in (("조사", 90), ("코딩", 120), ("목차", 60), ("정리", 30), ("발표", 45))]}
    gid = (await api.post("/goals", json=body, headers=auth(USER_A))).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=auth(USER_A))).json()
    return {t["title"]: t["id"] for t in rm["unassigned_tasks"]}


def _rec(api, tid, body):
    return api.post(f"/tasks/{tid}/progress", json=body, headers=auth(USER_A))


def _create(api, week=WEEK, uid=USER_A):
    return api.post("/reviews/weekly", json={"week_start": week}, headers=auth(uid))


async def test_metrics_from_records(api, tasks):
    await _rec(api, tasks["조사"], {"status": "partial", "percent": 50, "performed_on": "2026-11-24"})
    await _rec(api, tasks["코딩"], {"status": "done", "performed_on": "2026-11-25"})
    await _rec(api, tasks["목차"], {"status": "postponed", "performed_on": "2026-11-25"})
    await _rec(api, tasks["정리"], {"status": "skipped", "performed_on": "2026-11-29"})  # 일요일까지 그 주
    await _rec(api, tasks["발표"], {"status": "done", "performed_on": "2026-11-22"})  # 지난주 실적

    res = await _create(api)
    assert res.status_code == 201
    r = res.json()
    assert r["period"] == {"week_start": WEEK, "week_end": "2026-11-29"}
    assert r["metrics"] == {"completed_task_count": 1, "partial_task_count": 1, "postponed_task_count": 1,
                            "skipped_task_count": 1, "completed_est_minutes": 120}
    assert [ref["task_id"] for ref in r["references"]] == sorted(
        [tasks["조사"], tasks["코딩"], tasks["목차"], tasks["정리"]])
    assert r["narrative"] is None  # B2가 작성


async def test_latest_record_per_task_with_correction_and_undo(api, tasks):
    """정정은 원래 실행일을 유지하므로 그 주 집계에 반영되고, 취소로 todo가 되면 세지 않는다."""
    e1 = (await _rec(api, tasks["조사"], {"status": "done", "performed_on": "2026-11-24"})).json()["event_id"]
    await api.post(f"/tasks/{tasks['조사']}/progress/{e1}/corrections", json={"status": "partial", "percent": 70},
                   headers=auth(USER_A))
    e2 = (await _rec(api, tasks["코딩"], {"status": "done", "performed_on": "2026-11-24"})).json()["event_id"]
    await api.post(f"/tasks/{tasks['코딩']}/progress/{e2}/undo", json={}, headers=auth(USER_A))

    m = (await _create(api)).json()["metrics"]
    assert (m["completed_task_count"], m["partial_task_count"]) == (0, 1)


async def test_same_week_returns_existing_200(api, tasks):
    await _rec(api, tasks["코딩"], {"status": "done", "performed_on": "2026-11-25"})
    first = await _create(api)
    await _rec(api, tasks["조사"], {"status": "done", "performed_on": "2026-11-25"})  # 생성 후 기록
    again = await _create(api)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert (await api.get(f"/reviews/weekly?week={WEEK}", headers=auth(USER_A))).json() == first.json()


async def test_no_records_week(api, tasks):
    r = (await _create(api, NEXT)).json()
    assert r["metrics"] == {"completed_task_count": 0, "partial_task_count": 0, "postponed_task_count": 0,
                            "skipped_task_count": 0, "completed_est_minutes": 0}
    assert r["references"] == []
    assert r["narrative"] == "이번 주에는 판단할 실행 기록이 부족해요."


async def test_review_reward_once_per_week(api, tasks):
    await _create(api)
    await _create(api)
    await _create(api, NEXT)
    history = (await api.get("/rewards", headers=auth(USER_A))).json()["history"]
    assert [(h["reward_type"], h["acorn_delta"]) for h in history] == [("weekly_review", 3), ("weekly_review", 3)]


async def test_set_narrative(api, tasks, session_factory):
    rid = (await _create(api)).json()["id"]
    async with session_factory() as s:
        out = await review_service.set_narrative(s, USER_A, rid, NarrativeIn(narrative="기록할 실적이 없었어요."))
    assert out.narrative == "기록할 실적이 없었어요."
    got = (await api.get(f"/reviews/weekly?week={WEEK}", headers=auth(USER_A))).json()
    assert got["narrative"] == "기록할 실적이 없었어요."
    async with session_factory() as s:
        with pytest.raises(Exception) as exc:
            await review_service.set_narrative(s, USER_B, rid, NarrativeIn(narrative="x"))
        assert exc.value.status_code == 404


async def test_get_missing_404_and_validation(api, tasks):
    res = await api.get(f"/reviews/weekly?week={WEEK}", headers=auth(USER_A))
    assert res.status_code == 404 and res.json() == {"detail": "회고를 찾을 수 없습니다."}
    assert (await api.get("/reviews/weekly?week=2026-11-24", headers=auth(USER_A))).status_code == 422
    assert (await _create(api, "2026-11-24")).status_code == 422
    assert (await api.post("/reviews/weekly", json={"week_start": WEEK, "metrics": {}},
                           headers=auth(USER_A))).status_code == 422
    assert (await api.get("/reviews/weekly")).status_code == 401


async def test_users_isolated(api, tasks):
    await _rec(api, tasks["코딩"], {"status": "done", "performed_on": "2026-11-25"})
    await _create(api)
    assert (await api.get(f"/reviews/weekly?week={WEEK}", headers=auth(USER_B))).status_code == 404
    rb = (await _create(api, uid=USER_B)).json()
    assert rb["metrics"]["completed_task_count"] == 0 and rb["references"] == []
