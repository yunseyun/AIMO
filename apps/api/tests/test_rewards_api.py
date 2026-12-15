"""도토리 지급·회수 (S-03 11번). 예시 수치는 정책 문서의 예시를 그대로 따른다."""

from datetime import date

import pytest

from app.services import goal_service, progress_service, reward_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

WEEK = "2026-11-23"
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service):
        monkeypatch.setattr(mod, "today_kst", lambda: date(2026, 11, 25))


async def _goal(api, minutes: list[int], uid=USER_A):
    await api.post("/semesters", json=FALL, headers=auth(uid))
    body = {"title": "포트폴리오",
            "milestones": [{"title": "기획", "month_index": 1, "completion_criteria": "주제 확정"}],
            "tasks": [{"title": f"작업{m}", "est_minutes": m, "done_criteria": "완료", "week_start": WEEK}
                      for m in minutes]}
    gid = (await api.post("/goals", json=body, headers=auth(uid))).json()["id"]
    rm = (await api.get(f"/goals/{gid}/roadmap", headers=auth(uid))).json()
    return gid, rm["milestones"][0]["id"], [t["id"] for t in rm["unassigned_tasks"]]


def _done(api, tid, uid=USER_A):
    return api.post(f"/tasks/{tid}/progress", json={"status": "done"}, headers=auth(uid))


async def _rewards(api, uid=USER_A):
    res = await api.get("/rewards", headers=auth(uid))
    assert res.status_code == 200
    return res.json()


async def test_empty(api):
    assert await _rewards(api) == {"acorns": 0, "task_minutes": 0, "carry_minutes": 0, "history": []}


async def test_accumulates_30_minutes_per_acorn(api):
    """누적 0분에서 60분 완료 → 2개. 10분 완료 → 0개(잔여 10분). 20분 완료 → 1개."""
    _, _, (t60, t10, t20) = await _goal(api, [60, 10, 20])
    await _done(api, t60)
    assert (await _rewards(api))["acorns"] == 2
    await _done(api, t10)
    r = await _rewards(api)
    assert (r["acorns"], r["task_minutes"], r["carry_minutes"]) == (2, 70, 10)
    await _done(api, t20)
    r = await _rewards(api)
    assert (r["acorns"], r["task_minutes"], r["carry_minutes"]) == (3, 90, 0)
    assert [(h["reward_type"], h["target_id"], h["minutes_delta"], h["acorn_delta"]) for h in r["history"]] == [
        ("task", t20, 20, 1), ("task", t10, 10, 0), ("task", t60, 60, 2)]


async def test_correction_claws_back_and_redone_pays_again(api):
    """10분·20분 완료로 1개 → 10분 작업을 partial로 정정하면 −10분·−1개 → 다시 완료하면 +10분·+1개."""
    _, _, (t10, t20) = await _goal(api, [10, 20])
    e10 = (await _done(api, t10)).json()["event_id"]
    await _done(api, t20)
    assert (await _rewards(api))["acorns"] == 1

    res = await api.post(f"/tasks/{t10}/progress/{e10}/corrections", json={"status": "partial", "percent": 50},
                         headers=auth(USER_A))
    assert res.status_code == 201
    r = await _rewards(api)
    assert (r["acorns"], r["task_minutes"]) == (0, 20)
    assert (r["history"][0]["minutes_delta"], r["history"][0]["acorn_delta"]) == (-10, -1)

    await _done(api, t10)
    r = await _rewards(api)
    assert (r["acorns"], r["task_minutes"]) == (1, 30)


async def test_undo_done_claws_back(api):
    _, _, (t60,) = await _goal(api, [60])
    eid = (await _done(api, t60)).json()["event_id"]
    assert (await _rewards(api))["acorns"] == 2
    assert (await api.post(f"/tasks/{t60}/progress/{eid}/undo", json={}, headers=auth(USER_A))).status_code == 201
    r = await _rewards(api)
    assert (r["acorns"], r["task_minutes"]) == (0, 0)


async def test_partial_and_repeated_done_report_do_not_pay(api):
    _, _, (t60,) = await _goal(api, [60])
    await api.post(f"/tasks/{t60}/progress", json={"status": "partial", "percent": 90}, headers=auth(USER_A))
    assert (await _rewards(api))["acorns"] == 0
    await _done(api, t60)
    await _done(api, t60)  # 같은 완료 보고를 다시 보내도
    r = await _rewards(api)
    assert (r["acorns"], len(r["history"])) == (2, 1)


async def test_reward_minutes_fixed_at_plan_time(api):
    """조정안으로 예상 시간을 바꿔도 보상 분은 처음 계획에 들어갈 때의 값이다."""
    _, _, (t60,) = await _goal(api, [60])
    p = (await api.post("/proposals", json={"week_start": WEEK, "reason": "줄이기",
                                            "changes": [{"task_id": t60, "action": "set_minutes", "new_est_minutes": 15}]},
                        headers=auth(USER_A))).json()
    assert (await api.post(f"/proposals/{p['id']}/approve", json={}, headers=auth(USER_A))).status_code == 200
    await _done(api, t60)
    assert (await _rewards(api))["task_minutes"] == 60


async def test_milestone_and_goal_once(api):
    gid, mid, _ = await _goal(api, [])
    for _ in range(2):
        await api.post(f"/milestones/{mid}/complete", json={}, headers=auth(USER_A))
        await api.post(f"/goals/{gid}/complete", json={}, headers=auth(USER_A))
    r = await _rewards(api)
    assert r["acorns"] == 40
    assert [(h["reward_type"], h["acorn_delta"], h["minutes_delta"]) for h in r["history"]] == [
        ("goal", 30, 0), ("milestone", 10, 0)]


async def test_grant_is_idempotent_on_retry(api, session_factory):
    gid, _, _ = await _goal(api, [])
    async with session_factory() as s:
        async with s.begin():
            assert await reward_service.grant_achievement(s, USER_A, "goal", gid) == 30
            assert await reward_service.grant_achievement(s, USER_A, "goal", gid) == 0
    assert (await _rewards(api))["acorns"] == 30


async def test_users_isolated(api):
    _, _, (ta,) = await _goal(api, [60], USER_A)
    await _goal(api, [30], USER_B)
    await _done(api, ta)
    assert (await _rewards(api, USER_A))["acorns"] == 2
    assert await _rewards(api, USER_B) == {"acorns": 0, "task_minutes": 0, "carry_minutes": 0, "history": []}
    assert (await api.get("/rewards")).status_code == 401


async def test_reward_cause_is_only_progress_event_for_task(api):
    gid, mid, (tid,) = await _goal(api, [60])
    done = await _done(api, tid)
    assert done.status_code == 201, done.text
    await api.post(f"/milestones/{mid}/complete", json={}, headers=auth(USER_A))
    await api.post(f"/goals/{gid}/complete", json={}, headers=auth(USER_A))
    history = (await _rewards(api))["history"]
    assert {h["reward_type"]: h["cause_event_id"] for h in history} == {
        "task": done.json()["event_id"], "milestone": None, "goal": None,
    }


async def test_receipt_lookup_is_owned_and_event_specific(api, session_factory):
    _, _, (tid,) = await _goal(api, [60])
    await _goal(api, [30], USER_B)
    done = await _done(api, tid)
    assert done.status_code == 201, done.text
    event = done.json()["event_id"]
    async with session_factory() as db:
        async with db.begin():
            assert "도토리 2개" in await reward_service.task_completion_notice_locked(db, USER_A, tid, event)
            assert not await reward_service.task_completion_notice_locked(db, USER_B, tid, event)
            assert not await reward_service.task_completion_notice_locked(db, USER_A, tid, event + 1000)
    assert (await _rewards(api))["acorns"] == 2
