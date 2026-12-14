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
    body = {"title": "포트폴리오", "description": "설명", "completion_criteria": "데모 완성",
            "milestones": [{"title": "기획", "month_index": 1, "completion_criteria": "주제 확정"}]}
    g = (await api.post("/goals", json=body, headers=auth(USER_A))).json()
    g["milestones"] = (await api.get(f"/goals/{g['id']}/roadmap", headers=auth(USER_A))).json()["milestones"]
    return g


async def test_patch_goal_only_sent_fields(api, goal):
    res = await api.patch(f"/goals/{goal['id']}", json={"completion_criteria": "데모와 소개 자료 완성"}, headers=auth(USER_A))
    assert res.status_code == 200
    assert (res.json()["title"], res.json()["description"], res.json()["completion_criteria"]) == (
        "포트폴리오", "설명", "데모와 소개 자료 완성")
    res = await api.patch(f"/goals/{goal['id']}", json={"description": None}, headers=auth(USER_A))
    assert res.json()["description"] is None


@pytest.mark.parametrize("body", [{"title": None}, {"title": ""}, {"deadline": "2026-12-31"}, {"status": "done"}])
async def test_patch_goal_invalid_422(api, goal, body):
    assert (await api.patch(f"/goals/{goal['id']}", json=body, headers=auth(USER_A))).status_code == 422
    assert (await api.get(f"/goals/{goal['id']}", headers=auth(USER_A))).json()["title"] == "포트폴리오"


async def test_add_milestone_and_roadmap_order(api, goal):
    res = await api.post(f"/goals/{goal['id']}/milestones",
                         json={"title": "발표", "month_index": 3, "completion_criteria": "자료 완성"}, headers=auth(USER_A))
    assert res.status_code == 201
    m = res.json()
    assert m == {"id": m["id"], "goal_id": goal["id"], "title": "발표", "month_index": 3,
                 "completion_criteria": "자료 완성", "status": "todo", "completed_at": None, "archived_at": None}
    await api.post(f"/goals/{goal['id']}/milestones",
                   json={"title": "구현", "month_index": 2, "completion_criteria": "동작"}, headers=auth(USER_A))
    rm = (await api.get(f"/goals/{goal['id']}/roadmap", headers=auth(USER_A))).json()
    assert [x["month_index"] for x in rm["milestones"]] == [1, 2, 3]


@pytest.mark.parametrize("body", [{"title": "x", "month_index": 0, "completion_criteria": "c"},
                                  {"title": "x", "month_index": 1}])
async def test_add_milestone_invalid_422(api, goal, body):
    assert (await api.post(f"/goals/{goal['id']}/milestones", json=body, headers=auth(USER_A))).status_code == 422


async def test_patch_milestone(api, goal):
    mid = goal["milestones"][0]["id"]
    res = await api.patch(f"/milestones/{mid}", json={"month_index": 2, "title": "기획 확정"}, headers=auth(USER_A))
    assert res.status_code == 200
    assert (res.json()["month_index"], res.json()["title"], res.json()["completion_criteria"]) == (2, "기획 확정", "주제 확정")


@pytest.mark.parametrize("body", [{"month_index": None}, {"completion_criteria": None}, {"month_index": 0}, {"status": "done"}])
async def test_patch_milestone_invalid_422(api, goal, body):
    assert (await api.patch(f"/milestones/{goal['milestones'][0]['id']}", json=body, headers=auth(USER_A))).status_code == 422


async def test_isolation(api, goal):
    mid = goal["milestones"][0]["id"]
    res = await api.patch(f"/goals/{goal['id']}", json={"title": "x"}, headers=auth(USER_B))
    assert res.status_code == 404 and res.json() == {"detail": "목표를 찾을 수 없습니다."}
    res = await api.post(f"/goals/{goal['id']}/milestones", json={"title": "x", "month_index": 1, "completion_criteria": "c"},
                         headers=auth(USER_B))
    assert res.status_code == 404
    res = await api.patch(f"/milestones/{mid}", json={"title": "x"}, headers=auth(USER_B))
    assert res.status_code == 404 and res.json() == {"detail": "마일스톤을 찾을 수 없습니다."}
    rm = (await api.get(f"/goals/{goal['id']}/roadmap", headers=auth(USER_A))).json()
    assert (rm["goal"]["title"], len(rm["milestones"]), rm["milestones"][0]["title"]) == ("포트폴리오", 1, "기획")


async def test_requires_auth(api):
    assert (await api.patch("/goals/1", json={})).status_code == 401
    assert (await api.patch("/milestones/1", json={})).status_code == 401
