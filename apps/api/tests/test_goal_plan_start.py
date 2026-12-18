"""목표 계획 시작일(plan_start): 현재 이후를 기준 주로 잡는 스냅샷과 확정 재검증."""
from datetime import date

import pytest

from app.errors import ConflictError
from app.schemas.goal import GoalCreate
from app.schemas.goal_onboarding import GoalOnboardingDraft
from app.services import goal_onboarding_service
from tests.conftest import USER_A, auth

pytestmark = pytest.mark.anyio
TODAY = date(2026, 12, 16)  # 수요일, 이번 주 월요일 = 12-14


async def _semester(api, start="2026-12-01", end="2027-02-28"):
    r = await api.post("/semesters", headers=auth(USER_A), json={"name": "겨울", "start_date": start, "end_date": end})
    assert r.status_code == 201, r.text


async def _snapshot(session_factory, today=TODAY, plan_start=None):
    async with session_factory() as db:
        return await goal_onboarding_service.get_snapshot(db, USER_A, today, plan_start)


async def test_default_starts_this_week(api, session_factory):
    await _semester(api)
    snap = await _snapshot(session_factory)
    assert snap.reference_date == TODAY
    assert [w.week_start for w in snap.weeks] == [date(2026, 12, 14), date(2026, 12, 21)]


async def test_future_plan_start_moves_weeks(api, session_factory):
    await _semester(api)
    snap = await _snapshot(session_factory, plan_start=date(2027, 1, 14))
    assert snap.reference_date == date(2027, 1, 14)
    assert [w.week_start for w in snap.weeks] == [date(2027, 1, 11), date(2027, 1, 18)]


async def test_past_plan_start_is_today(api, session_factory):
    await _semester(api)
    snap = await _snapshot(session_factory, plan_start=date(2026, 12, 1))
    assert snap.reference_date == TODAY


async def test_plan_start_in_last_week_keeps_one_week(api, session_factory):
    await _semester(api)
    snap = await _snapshot(session_factory, plan_start=date(2027, 2, 24))
    assert [w.week_start for w in snap.weeks] == [date(2027, 2, 22)]


async def test_plan_start_after_semester_end_409(api, session_factory):
    await _semester(api)
    with pytest.raises(ConflictError):
        await _snapshot(session_factory, plan_start=date(2027, 3, 1))


async def _confirmed_availability(api, *weeks):
    for w in weeks:
        r = await api.put("/availability", headers=auth(USER_A),
                          json={"week_start": w, "available_minutes": 600, "source": "user"})
        assert r.status_code == 200, r.text


def _draft(snapshot, week):
    goal = GoalCreate(title="토익 850", completion_criteria="성적표 850 이상",
                      tasks=[{"title": "모의고사", "est_minutes": 120, "done_criteria": "1회 풀이", "week_start": week}])
    return GoalOnboardingDraft(draft_id="d1", snapshot=snapshot, goals=[goal])


async def test_validate_keeps_future_plan_start(api, session_factory):
    await _semester(api)
    await _confirmed_availability(api, "2027-01-11", "2027-01-18")
    snap = await _snapshot(session_factory, plan_start=date(2027, 1, 14))
    draft = _draft(snap, "2027-01-11")
    async with session_factory() as db, db.begin():
        await goal_onboarding_service.validate_locked(db, USER_A, draft, TODAY)  # 409 없이 통과


async def test_validate_conflicts_when_reference_passed(api, session_factory):
    await _semester(api)
    await _confirmed_availability(api, "2026-12-14", "2026-12-21")
    snap = await _snapshot(session_factory)
    draft = _draft(snap, "2026-12-14")
    async with session_factory() as db, db.begin():
        with pytest.raises(ConflictError):
            await goal_onboarding_service.validate_locked(db, USER_A, draft, date(2026, 12, 22))
