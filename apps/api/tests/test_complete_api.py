from datetime import date

import pytest

from app.services import goal_service
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(goal_service, "today_kst", lambda: date(2026, 11, 25))


@pytest.fixture
async def goal(api):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    await api.get("/me", headers=auth(USER_B))
    body = {"title": "포트폴리오", "completion_criteria": "데모 완성",
            "milestones": [{"title": "기획", "month_index": 1, "completion_criteria": "주제 확정"}]}
    g = (await api.post("/goals", json=body, headers=auth(USER_A))).json()
    g["milestone_id"] = (await api.get(f"/goals/{g['id']}/roadmap", headers=auth(USER_A))).json()["milestones"][0]["id"]
    return g


async def test_complete_milestone(api, goal):
    res = await api.post(f"/milestones/{goal['milestone_id']}/complete", json={}, headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json()["status"] == "done" and res.json()["completed_at"] is not None
    rm = (await api.get(f"/goals/{goal['id']}/roadmap", headers=auth(USER_A))).json()
    assert rm["milestones"][0]["status"] == "done"
    assert rm["goal"]["status"] == "active"  # 마일스톤 달성이 목표 달성을 뜻하지 않는다


async def test_complete_goal(api, goal):
    res = await api.post(f"/goals/{goal['id']}/complete", json={}, headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json()["status"] == "done" and res.json()["completed_at"] is not None
    assert (await api.get(f"/goals/{goal['id']}", headers=auth(USER_A))).json()["status"] == "done"


@pytest.mark.parametrize("kind", ["milestones", "goals"])
async def test_complete_again_keeps_first_record(api, goal, kind):
    rid = goal["milestone_id"] if kind == "milestones" else goal["id"]
    first = (await api.post(f"/{kind}/{rid}/complete", json={}, headers=auth(USER_A))).json()
    again = await api.post(f"/{kind}/{rid}/complete", json={}, headers=auth(USER_A))
    assert again.status_code == 200 and again.json() == first


@pytest.mark.parametrize("kind", ["milestones", "goals"])
async def test_complete_other_user_404(api, goal, kind):
    rid = goal["milestone_id"] if kind == "milestones" else goal["id"]
    res = await api.post(f"/{kind}/{rid}/complete", json={}, headers=auth(USER_B))
    assert res.status_code == 404
    assert (await api.post(f"/{kind}/9999/complete", json={}, headers=auth(USER_A))).status_code == 404
    assert (await api.post(f"/{kind}/{rid}/complete", json={})).status_code == 401
