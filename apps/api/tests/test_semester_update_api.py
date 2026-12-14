from datetime import date

import pytest

from app.services import goal_service
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}
WINTER = {"name": "겨울", "start_date": "2026-12-21", "end_date": "2027-02-28"}
H = auth(USER_A)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(goal_service, "today_kst", lambda: date(2026, 11, 25))


@pytest.fixture
async def sem(api):
    await api.get("/me", headers=auth(USER_B))
    fall = (await api.post("/semesters", json=FALL, headers=H)).json()
    winter = (await api.post("/semesters", json=WINTER, headers=H)).json()
    body = {"title": "포트폴리오",
            "milestones": [{"title": "발표", "month_index": 3, "completion_criteria": "c"}],
            "tasks": [{"title": "12월 둘째 주", "est_minutes": 60, "done_criteria": "c", "milestone_index": 0,
                       "week_start": "2026-12-07"},
                      {"title": "12월 셋째 주", "est_minutes": 60, "done_criteria": "c", "week_start": "2026-12-14"},
                      {"title": "미배정", "est_minutes": 60, "done_criteria": "c"}]}
    gid = (await api.post("/goals", json=body, headers=H)).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=H)).json()
    tasks = {t["title"]: t["id"] for t in rm["milestones"][0]["tasks"] + rm["unassigned_tasks"]}
    return {"fall": fall["id"], "winter": winter["id"], "m": rm["milestones"][0]["id"], "t": tasks}


def _patch(api, sid, body, uid=USER_A):
    return api.patch(f"/semesters/{sid}", json=body, headers=auth(uid))


async def test_rename_and_extend(api, sem):
    res = await _patch(api, sem["fall"], {"name": "2026 가을", "start_date": "2026-08-25"})
    assert res.status_code == 200
    assert res.json() == {"id": sem["fall"], "name": "2026 가을", "start_date": "2026-08-25", "end_date": "2026-12-20"}


async def test_shrink_with_open_tasks_outside_409(api, sem):
    """12/13로 줄이면 12/14 주 작업이 벗어난다. 12/7 주(월~일)는 범위와 겹치므로 괜찮다."""
    res = await _patch(api, sem["fall"], {"end_date": "2026-12-13"})
    assert res.status_code == 409
    assert res.json() == {"detail": "학기 범위를 벗어나는 계획이 있어요. 먼저 조정해 주세요.",
                          "affected": {"milestone_ids": [], "task_ids": [sem["t"]["12월 셋째 주"]]}}
    assert (await api.get("/semesters/current", headers=H)).json()["end_date"] == "2026-12-20"

    res = await _patch(api, sem["fall"], {"end_date": "2026-12-06"})
    assert res.json()["affected"] == {"milestone_ids": [sem["m"]],
                                      "task_ids": [sem["t"]["12월 둘째 주"], sem["t"]["12월 셋째 주"]]}


async def test_shrink_allowed_when_outside_tasks_done_or_archived(api, sem):
    await api.post(f"/tasks/{sem['t']['12월 셋째 주']}/progress", json={"status": "done"}, headers=H)
    assert (await _patch(api, sem["fall"], {"end_date": "2026-12-13"})).status_code == 200
    await api.post(f"/tasks/{sem['t']['12월 둘째 주']}/archive", json={}, headers=H)
    assert (await _patch(api, sem["fall"], {"end_date": "2026-12-06"})).status_code == 200


async def test_overlap_409_and_invalid_422(api, sem):
    res = await _patch(api, sem["fall"], {"end_date": "2026-12-25"})
    assert res.status_code == 409 and res.json() == {"detail": "기존 학기와 기간이 겹칩니다."}
    res = await _patch(api, sem["winter"], {"start_date": "2027-03-01"})
    assert res.status_code == 422
    for body in ({"name": None}, {"name": ""}, {"end_date": None}, {"id": 3}):
        assert (await _patch(api, sem["fall"], body)).status_code == 422


async def test_other_user_404(api, sem):
    assert (await _patch(api, sem["fall"], {"name": "x"}, USER_B)).status_code == 404
    assert (await _patch(api, 9999, {"name": "x"})).status_code == 404
    assert (await api.patch(f"/semesters/{sem['fall']}", json={"name": "x"})).status_code == 401
