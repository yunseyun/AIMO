from datetime import date

import pytest
from sqlalchemy import func, select

from app.models import Goal, Milestone, Task
from app.services import goal_service
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}

GOAL = {
    "title": "포트폴리오 프로젝트 완성",
    "description": "학기 안에 시연 가능한 프로젝트를 완성한다.",
    "completion_criteria": "작동하는 데모와 프로젝트 소개 자료 완성",
    "deadline": None,
    "milestones": [
        {"title": "프로젝트 기획 확정", "month_index": 1, "completion_criteria": "주제와 핵심 기능 목록 확정"},
        {"title": "데모 완성", "month_index": 2, "completion_criteria": "핵심 기능을 직접 시연할 수 있음"},
    ],
    "tasks": [
        {"title": "주제 후보 3개 정리", "est_minutes": 60, "milestone_index": 0,
         "done_criteria": "후보 3개와 장단점 메모 작성", "week_start": "2026-11-23"},
        {"title": "참고 서비스 모으기", "est_minutes": 30, "done_criteria": "링크 5개"},
        {"title": "데모 시나리오 초안", "est_minutes": 45, "milestone_index": 1, "done_criteria": "시나리오 1쪽"},
    ],
}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(goal_service, "today_kst", lambda: date(2026, 11, 30))


@pytest.fixture
async def semester_a(api):
    res = await api.post("/semesters", json=FALL, headers=auth(USER_A))
    assert res.status_code == 201
    return res.json()


async def _count(session_factory, model) -> int:
    async with session_factory() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


async def test_create_goal_201_matches_spec(api, semester_a):
    res = await api.post("/goals", json=GOAL, headers=auth(USER_A))
    assert res.status_code == 201
    body = res.json()
    assert body == {
        "id": body["id"],
        "semester_id": semester_a["id"],
        "title": GOAL["title"],
        "description": GOAL["description"],
        "completion_criteria": GOAL["completion_criteria"],
        "deadline": None,
        "status": "active",
        "completed_at": None,
        "archived_at": None,
    }


async def test_deadline_not_filled_from_semester(api, semester_a):
    body = {k: v for k, v in GOAL.items() if k != "deadline"}
    res = await api.post("/goals", json=body, headers=auth(USER_A))
    assert res.json()["deadline"] is None


async def test_roadmap_structure(api, semester_a):
    goal_id = (await api.post("/goals", json=GOAL, headers=auth(USER_A))).json()["id"]
    res = await api.get(f"/goals/{goal_id}/roadmap", headers=auth(USER_A))
    assert res.status_code == 200
    rm = res.json()

    assert rm["goal"]["id"] == goal_id
    m1, m2 = rm["milestones"]
    assert (m1["title"], m1["month_index"], m1["status"]) == ("프로젝트 기획 확정", 1, "todo")
    assert m1["completion_criteria"] == "주제와 핵심 기능 목록 확정"
    assert [t["title"] for t in m1["tasks"]] == ["주제 후보 3개 정리"]
    t = m1["tasks"][0]
    assert t == {
        "id": t["id"], "goal_id": goal_id, "milestone_id": m1["id"], "title": "주제 후보 3개 정리",
        "est_minutes": 60, "done_criteria": "후보 3개와 장단점 메모 작성", "week_start": "2026-11-23",
        "status": "todo", "progress_percent": 0, "archived_at": None,
    }
    # 마일스톤에 연결됐지만 주 미배정 → 해당 마일스톤 tasks에
    assert [(t["title"], t["week_start"]) for t in m2["tasks"]] == [("데모 시나리오 초안", None)]
    # 마일스톤 미연결 → unassigned_tasks
    assert [t["title"] for t in rm["unassigned_tasks"]] == ["참고 서비스 모으기"]
    assert rm["unassigned_tasks"][0]["milestone_id"] is None


async def test_goal_without_milestones_and_tasks(api, semester_a):
    goal_id = (await api.post("/goals", json={"title": "운동 습관"}, headers=auth(USER_A))).json()["id"]
    rm = (await api.get(f"/goals/{goal_id}/roadmap", headers=auth(USER_A))).json()
    assert rm["milestones"] == [] and rm["unassigned_tasks"] == []


async def test_list_and_get(api, semester_a):
    assert (await api.get("/goals", headers=auth(USER_A))).json() == []
    g1 = (await api.post("/goals", json=GOAL, headers=auth(USER_A))).json()
    g2 = (await api.post("/goals", json={"title": "토익 800"}, headers=auth(USER_A))).json()
    assert [g["id"] for g in (await api.get("/goals", headers=auth(USER_A))).json()] == [g1["id"], g2["id"]]
    assert (await api.get(f"/goals/{g1['id']}", headers=auth(USER_A))).json() == g1


async def test_no_current_semester_409_and_nothing_saved(api, session_factory):
    res = await api.post("/goals", json=GOAL, headers=auth(USER_A))
    assert res.status_code == 409
    assert res.json() == {"detail": "목표를 저장할 학기를 먼저 설정하거나 선택해 주세요."}
    assert await _count(session_factory, Goal) == 0


async def test_semester_already_ended_409(api, monkeypatch):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    monkeypatch.setattr(goal_service, "today_kst", lambda: date(2026, 12, 21))
    assert (await api.post("/goals", json=GOAL, headers=auth(USER_A))).status_code == 409


@pytest.mark.parametrize(
    "patch",
    [
        {"title": ""},
        {"milestones": [{"title": "x", "month_index": 0, "completion_criteria": "c"}]},
        {"tasks": [{"title": "x", "est_minutes": 30, "done_criteria": "c", "milestone_index": 2}]},
        {"tasks": [{"title": "x", "est_minutes": 30, "done_criteria": "c", "milestone_index": -1}]},
        {"tasks": [{"title": "x", "est_minutes": 30, "done_criteria": "c", "week_start": "2026-11-25"}]},  # 수요일
        {"tasks": [{"title": "x", "est_minutes": -5, "done_criteria": "c"}]},
        {"tasks": [{"title": "x", "est_minutes": 30}]},  # done_criteria 누락
        {"deadline": "내일"},
    ],
)
async def test_invalid_goal_422_and_nothing_saved(api, semester_a, session_factory, patch):
    res = await api.post("/goals", json={**GOAL, **patch}, headers=auth(USER_A))
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], str)
    for model in (Goal, Milestone, Task):
        assert await _count(session_factory, model) == 0


async def test_requires_auth(api):
    assert (await api.post("/goals", json=GOAL)).status_code == 401
    assert (await api.get("/goals")).status_code == 401
    assert (await api.get("/goals/1")).status_code == 401
    assert (await api.get("/goals/1/roadmap")).status_code == 401


async def test_other_users_goal_is_404(api, semester_a):
    goal_id = (await api.post("/goals", json=GOAL, headers=auth(USER_A))).json()["id"]
    await api.post("/semesters", json=FALL, headers=auth(USER_B))

    for path in (f"/goals/{goal_id}", f"/goals/{goal_id}/roadmap"):
        res = await api.get(path, headers=auth(USER_B))
        assert res.status_code == 404
        assert res.json() == {"detail": "목표를 찾을 수 없습니다."}
    assert (await api.get("/goals", headers=auth(USER_B))).json() == []

    # 없는 목표도 같은 응답 (존재 여부를 드러내지 않음)
    assert (await api.get("/goals/9999", headers=auth(USER_A))).json() == {"detail": "목표를 찾을 수 없습니다."}


async def test_goal_links_to_own_current_semester(api, semester_a):
    b_sem = (await api.post("/semesters", json=FALL, headers=auth(USER_B))).json()
    b_goal = (await api.post("/goals", json={"title": "B 목표"}, headers=auth(USER_B))).json()
    assert b_goal["semester_id"] == b_sem["id"] != semester_a["id"]


async def test_failure_mid_transaction_rolls_back_everything(api, semester_a, session_factory, monkeypatch):
    from app.repositories import goal_repository

    original = goal_repository.add_all
    calls = {"n": 0}

    async def fail_on_tasks(db, objs):
        calls["n"] += 1
        if calls["n"] == 3:  # 목표·마일스톤 저장 후 작업 저장 단계에서 실패
            raise RuntimeError("boom")
        return await original(db, objs)

    monkeypatch.setattr(goal_repository, "add_all", fail_on_tasks)
    with pytest.raises(RuntimeError):
        await api.post("/goals", json=GOAL, headers=auth(USER_A))
    for model in (Goal, Milestone, Task):
        assert await _count(session_factory, model) == 0
