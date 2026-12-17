"""다람쥐 먹이주기 (POST /rewards/feed)."""

from datetime import date

import pytest

from app.services import goal_service, progress_service
from app.utils import time as time_utils
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

WEEK = "2026-11-23"
FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for mod in (goal_service, time_utils, progress_service):
        monkeypatch.setattr(mod, "today_kst", lambda: date(2026, 11, 25))


async def _task(api, minutes, uid=USER_A):
    await api.post("/semesters", json=FALL, headers=auth(uid))
    body = {"title": "포트폴리오", "tasks": [{"title": "작업", "est_minutes": minutes, "done_criteria": "완료",
                                         "week_start": WEEK}]}
    gid = (await api.post("/goals", json=body, headers=auth(uid))).json()["id"]
    return (await api.get(f"/goals/{gid}/roadmap", headers=auth(uid))).json()["unassigned_tasks"][0]["id"]


async def _done(api, tid, uid=USER_A):
    return (await api.post(f"/tasks/{tid}/progress", json={"status": "done"}, headers=auth(uid))).json()["event_id"]


def _feed(api, uid=USER_A):
    return api.post("/rewards/feed", headers=auth(uid))


async def _rewards(api, uid=USER_A):
    return (await api.get("/rewards", headers=auth(uid))).json()


async def test_feed_spends_one_acorn_and_records_history(api):
    await _done(api, await _task(api, 60))  # 2개
    res = await _feed(api)
    assert (res.status_code, res.json()) == (200, {"acorns": 1})
    assert (await _feed(api)).json() == {"acorns": 0}

    r = await _rewards(api)
    assert r["acorns"] == 0 and r["task_minutes"] == 60  # 먹이는 작업 누적 분을 바꾸지 않는다
    feeds = [h for h in r["history"] if h["reward_type"] == "feed"]
    assert [(h["target_id"], h["acorn_delta"], h["minutes_delta"], h["cause_event_id"]) for h in feeds] == [
        (0, -1, 0, None), (0, -1, 0, None)]
    assert r["history"][0]["reward_type"] == "feed"  # 최근 거래부터
    assert sum(h["acorn_delta"] for h in r["history"]) == r["acorns"]  # 잔액 = 원장 합계


async def test_no_acorns_409_and_unchanged(api):
    res = await _feed(api)
    assert (res.status_code, res.json()) == (409, {"detail": "줄 수 있는 도토리가 없어요."})
    assert await _rewards(api) == {"acorns": 0, "task_minutes": 0, "carry_minutes": 0, "history": []}


async def test_clawback_after_feed_goes_negative(api):
    """먹이를 준 뒤 완료를 취소하면 회수로 잔액이 음수가 된다 (0에서 멈추지 않음 — 반복 획득 방지)."""
    tid = await _task(api, 30)
    event = await _done(api, tid)
    assert (await _feed(api)).json() == {"acorns": 0}
    await api.post(f"/tasks/{tid}/progress/{event}/undo", json={}, headers=auth(USER_A))
    assert (await _rewards(api))["acorns"] == -1
    assert (await _feed(api)).status_code == 409

    await _done(api, tid)  # 다시 완료하면 0으로 돌아올 뿐 추가로 생기지 않는다
    r = await _rewards(api)
    assert r["acorns"] == 0 and sum(h["acorn_delta"] for h in r["history"]) == 0


async def test_feed_is_per_user(api):
    await _done(api, await _task(api, 30, USER_A), USER_A)
    await _done(api, await _task(api, 60, USER_B), USER_B)
    assert (await _feed(api, USER_A)).json() == {"acorns": 0}
    assert (await _feed(api, USER_B)).json() == {"acorns": 1}
    assert [h["reward_type"] for h in (await _rewards(api, USER_B))["history"]].count("feed") == 1
    assert (await api.post("/rewards/feed")).status_code == 401
