from datetime import date

import pytest

from app.models import User
from app.services import goal_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

THIS_MON, LAST_MON, NEXT_MON = "2026-11-23", "2026-11-16", "2026-11-30"
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    today = date(2026, 11, 25)  # 수요일, 이번 주 = 11/23
    monkeypatch.setattr(goal_service, "today_kst", lambda: today)
    monkeypatch.setattr(time_utils, "today_kst", lambda: today)


async def _pv(session_factory, uid=USER_A) -> int:
    async with session_factory() as s:
        u = await s.get(User, uid)
        return u.plan_version if u else 0


async def _put(api, minutes, source="user", week=THIS_MON, uid=USER_A):
    return await api.put("/availability", json={"week_start": week, "available_minutes": minutes, "source": source},
                         headers=auth(uid))


# ---- 기본 패턴 ----

async def test_pattern_get_404_then_put_get(api):
    assert (await api.get("/availability-pattern", headers=auth(USER_A))).status_code == 404
    res = await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 120}, headers=auth(USER_A))
    assert res.status_code == 200 and res.json() == {"weekday_minutes": 60, "weekend_minutes": 120}
    await api.put("/availability-pattern", json={"weekday_minutes": 0, "weekend_minutes": 0}, headers=auth(USER_A))
    assert (await api.get("/availability-pattern", headers=auth(USER_A))).json() == {"weekday_minutes": 0, "weekend_minutes": 0}
    assert (await api.get("/availability-pattern", headers=auth(USER_B))).status_code == 404


@pytest.mark.parametrize("body", [{"weekday_minutes": -1, "weekend_minutes": 0}, {"weekday_minutes": 60}])
async def test_pattern_invalid_422(api, body):
    assert (await api.put("/availability-pattern", json=body, headers=auth(USER_A))).status_code == 422


# ---- 제안값 (첫 접속) ----

async def test_load_without_any_availability_is_null(api):
    res = await api.get("/load", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == {
        "available_minutes": None, "availability_source": None, "availability_confirmed": None,
        "usable_minutes": None, "remaining_minutes": 0, "overload_minutes": None,
        "over_available_minutes": None, "load_status": None, "feasible": None,
    }


async def test_suggestion_from_pattern(api, session_factory):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 120}, headers=auth(USER_A))
    pv = await _pv(session_factory)
    body = (await api.get("/load", headers=auth(USER_A))).json()
    assert body["available_minutes"] == 540 and body["availability_source"] == "pattern"
    assert body["availability_confirmed"] is False
    assert await _pv(session_factory) == pv  # 제안값 생성은 계획 버전을 올리지 않음


async def test_suggestion_prefers_last_week_confirmed(api):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 120}, headers=auth(USER_A))
    await _put(api, 300, week=LAST_MON)
    body = (await api.get("/load", headers=auth(USER_A))).json()
    assert (body["available_minutes"], body["availability_source"], body["availability_confirmed"]) == (300, "last_week", False)


async def test_suggestion_ignores_unconfirmed_last_week(api):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 0}, headers=auth(USER_A))
    await api.get("/load", params={"week_start": LAST_MON}, headers=auth(USER_A))  # 지난주 제안(미확정) 생성
    body = (await api.get("/load", headers=auth(USER_A))).json()
    assert (body["available_minutes"], body["availability_source"]) == (300, "pattern")


async def test_suggestion_row_kept_after_pattern_change(api):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 0}, headers=auth(USER_A))
    await api.get("/load", headers=auth(USER_A))
    await api.put("/availability-pattern", json={"weekday_minutes": 0, "weekend_minutes": 0}, headers=auth(USER_A))
    assert (await api.get("/load", headers=auth(USER_A))).json()["available_minutes"] == 300


# ---- PUT / confirm / undo ----

async def test_put_availability(api, session_factory):
    pv = await _pv(session_factory)
    res = await _put(api, 480)
    assert res.status_code == 200
    assert res.json() == {"week_start": THIS_MON, "available_minutes": 480, "source": "user", "confirmed": True}
    assert await _pv(session_factory) == pv + 1
    load = (await api.get("/load", headers=auth(USER_A))).json()
    assert (load["available_minutes"], load["availability_source"], load["availability_confirmed"]) == (480, "user", True)


async def test_put_defaults_to_this_week_and_zero_is_valid(api):
    res = await api.put("/availability", json={"available_minutes": 0, "source": "chat"}, headers=auth(USER_A))
    assert res.json() == {"week_start": THIS_MON, "available_minutes": 0, "source": "chat", "confirmed": True}
    load = (await api.get("/load", headers=auth(USER_A))).json()
    assert load["available_minutes"] == 0 and load["load_status"] == "within"


async def test_put_same_minutes_does_not_bump_version(api, session_factory):
    await _put(api, 480)
    pv = await _pv(session_factory)
    await _put(api, 480, source="chat")
    assert await _pv(session_factory) == pv


@pytest.mark.parametrize(
    "body",
    [
        {"week_start": "2026-11-25", "available_minutes": 60, "source": "user"},  # 수요일
        {"week_start": THIS_MON, "available_minutes": -1, "source": "user"},
        {"week_start": THIS_MON, "available_minutes": 60, "source": "pattern"},  # 서버만 쓰는 출처
        {"week_start": THIS_MON, "available_minutes": 60},
    ],
)
async def test_put_invalid_422(api, body):
    assert (await api.put("/availability", json=body, headers=auth(USER_A))).status_code == 422


async def test_confirm_suggestion(api, session_factory):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 120}, headers=auth(USER_A))
    pv = await _pv(session_factory)
    res = await api.post(f"/availability/{THIS_MON}/confirm", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == {"week_start": THIS_MON, "available_minutes": 540, "source": "pattern", "confirmed": True}
    assert await _pv(session_factory) == pv  # 값은 그대로
    # 다시 확인해도 같은 결과
    assert (await api.post(f"/availability/{THIS_MON}/confirm", headers=auth(USER_A))).json() == res.json()


async def test_confirm_without_any_value_409(api):
    res = await api.post(f"/availability/{THIS_MON}/confirm", headers=auth(USER_A))
    assert res.status_code == 409


async def test_confirm_non_monday_422(api):
    assert (await api.post("/availability/2026-11-25/confirm", headers=auth(USER_A))).status_code == 422


async def test_undo_restores_previous_value(api, session_factory):
    """S-03 시나리오: 480분 확정 → 대화로 240분 → [실행 취소] → 480분 복원."""
    await _put(api, 480)
    await _put(api, 240, source="chat")
    pv = await _pv(session_factory)
    res = await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == {"week_start": THIS_MON, "available_minutes": 480, "source": "user", "confirmed": True}
    assert await _pv(session_factory) == pv + 1
    # 연속 취소는 막는다 (마지막 이력이 취소)
    assert (await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_A))).status_code == 409


async def test_undo_restores_suggestion_state(api):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 120}, headers=auth(USER_A))
    await api.get("/load", headers=auth(USER_A))  # 제안 540 (미확정)
    await _put(api, 240, source="chat")
    res = await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_A))
    assert res.json() == {"week_start": THIS_MON, "available_minutes": 540, "source": "pattern", "confirmed": False}


async def test_undo_confirm(api):
    await api.put("/availability-pattern", json={"weekday_minutes": 60, "weekend_minutes": 120}, headers=auth(USER_A))
    await api.post(f"/availability/{THIS_MON}/confirm", headers=auth(USER_A))
    res = await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_A))
    assert res.json()["confirmed"] is False


async def test_undo_first_put_removes_row(api):
    await _put(api, 240)
    res = await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == {"week_start": THIS_MON, "available_minutes": None, "source": None, "confirmed": None}
    assert (await api.get("/load", headers=auth(USER_A))).json()["available_minutes"] is None


async def test_undo_nothing_409(api):
    res = await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_A))
    assert res.status_code == 409


async def test_weeks_and_users_are_independent(api):
    await _put(api, 480)
    await _put(api, 100, week=NEXT_MON)
    await _put(api, 60, uid=USER_B)
    assert (await api.get("/load", headers=auth(USER_A))).json()["available_minutes"] == 480
    assert (await api.post(f"/availability/{THIS_MON}/undo", headers=auth(USER_B))).json()["available_minutes"] is None
    assert (await api.get("/load", headers=auth(USER_A))).json()["available_minutes"] == 480


# ---- 부하 (작업과 함께) ----

@pytest.fixture
async def seeded_week(api, session_factory):
    from sqlalchemy import update

    from app.models import Task

    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    goal = {"title": "포트폴리오", "tasks": [
        {"title": "완료됨", "est_minutes": 60, "done_criteria": "c", "week_start": THIS_MON},
        {"title": "조사", "est_minutes": 90, "done_criteria": "c", "week_start": THIS_MON},
        {"title": "구현", "est_minutes": 120, "done_criteria": "c", "week_start": THIS_MON},
        {"title": "발표", "est_minutes": 90, "done_criteria": "c", "week_start": THIS_MON},
        {"title": "다음 주", "est_minutes": 500, "done_criteria": "c", "week_start": NEXT_MON},
        {"title": "미배정", "est_minutes": 500, "done_criteria": "c"},
    ]}
    await api.post("/goals", json=goal, headers=auth(USER_A))
    async with session_factory() as s, s.begin():
        await s.execute(update(Task).where(Task.title == "완료됨").values(status="done", progress_percent=100))
        await s.execute(update(Task).where(Task.title == "조사").values(status="partial", progress_percent=50))


async def test_load_with_tasks_spec_example(api, seeded_week):
    await _put(api, 480)
    assert (await api.get("/load", headers=auth(USER_A))).json() == {
        "available_minutes": 480, "availability_source": "user", "availability_confirmed": True,
        "usable_minutes": 384, "remaining_minutes": 255, "overload_minutes": 0,
        "over_available_minutes": 0, "load_status": "within", "feasible": True,
    }


async def test_load_needs_adjustment_after_chat_240(api, seeded_week):
    """S-03 시나리오 2번: 4시간 → 남은 255분, 15분·63분 초과."""
    await _put(api, 480)
    await _put(api, 240, source="chat")
    body = (await api.get("/load", params={"week_start": THIS_MON}, headers=auth(USER_A))).json()
    assert (body["usable_minutes"], body["remaining_minutes"], body["overload_minutes"],
            body["over_available_minutes"], body["load_status"], body["feasible"]) == (192, 255, 63, 15, "needs_adjustment", False)


async def test_load_other_user_sees_own_only(api, seeded_week):
    body = (await api.get("/load", headers=auth(USER_B))).json()
    assert body["remaining_minutes"] == 0


async def test_load_invalid_week_422(api):
    assert (await api.get("/load", params={"week_start": "2026-11-25"}, headers=auth(USER_A))).status_code == 422


async def test_requires_auth(api):
    assert (await api.get("/load")).status_code == 401
    assert (await api.put("/availability", json={})).status_code == 401
    assert (await api.get("/availability-pattern")).status_code == 401
    assert (await api.post(f"/availability/{THIS_MON}/undo")).status_code == 401
