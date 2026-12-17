from datetime import date

import pytest

from app.services import semester_service
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

FALL = {"name": "2026-2", "start_date": "2026-09-01", "end_date": "2026-12-20"}
SPRING = {"name": "2027-1", "start_date": "2027-03-02", "end_date": "2027-06-20"}


@pytest.fixture
def today(monkeypatch):
    def set_today(d: date):
        monkeypatch.setattr(semester_service, "today_kst", lambda: d)

    set_today(date(2026, 11, 30))
    return set_today


async def test_create_semester_201(api):
    res = await api.post("/semesters", json=FALL, headers=auth(USER_A))
    assert res.status_code == 201
    body = res.json()
    assert body == {"id": body["id"], **FALL}


async def test_create_requires_auth(api):
    assert (await api.post("/semesters", json=FALL)).status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {**FALL, "end_date": "2026-08-31"},  # 종료일 < 시작일
        {**FALL, "name": ""},
        {**FALL, "start_date": "2026-13-01"},
        {"name": "x", "start_date": "2026-09-01"},  # end_date 누락
    ],
)
async def test_create_invalid_422(api, payload):
    res = await api.post("/semesters", json=payload, headers=auth(USER_A))
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], str)
    assert res.json()["detail"].startswith("입력 값이 올바르지 않습니다.")


async def test_same_start_and_end_allowed(api):
    res = await api.post("/semesters", json={**FALL, "end_date": FALL["start_date"]}, headers=auth(USER_A))
    assert res.status_code == 201


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2026-12-20", "2027-02-01"),  # 종료일 당일 겹침
        ("2026-08-01", "2026-09-01"),  # 시작일 당일 겹침
        ("2026-10-01", "2026-10-31"),  # 안에 포함
        ("2026-08-01", "2027-01-01"),  # 감쌈
    ],
)
async def test_overlapping_semester_409(api, start, end):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    res = await api.post("/semesters", json={"name": "겹침", "start_date": start, "end_date": end},
                         headers=auth(USER_A))
    assert res.status_code == 409
    assert res.json() == {"detail": "기존 학기와 기간이 겹칩니다."}


async def test_adjacent_semester_ok_and_other_user_not_overlap(api):
    assert (await api.post("/semesters", json=FALL, headers=auth(USER_A))).status_code == 201
    adjacent = {"name": "겨울", "start_date": "2026-12-21", "end_date": "2027-02-28"}
    assert (await api.post("/semesters", json=adjacent, headers=auth(USER_A))).status_code == 201
    # 다른 사용자는 같은 기간이어도 무관
    assert (await api.post("/semesters", json=FALL, headers=auth(USER_B))).status_code == 201


async def test_current_none_404(api, today):
    res = await api.get("/semesters/current", headers=auth(USER_A))
    assert res.status_code == 404
    assert res.json() == {"detail": "설정된 학기가 없습니다."}


async def test_current_rules(api, today):
    await api.post("/semesters", json=SPRING, headers=auth(USER_A))
    await api.post("/semesters", json=FALL, headers=auth(USER_A))

    # 학기 중: 진행 중인 학기
    today(date(2026, 11, 30))
    assert (await api.get("/semesters/current", headers=auth(USER_A))).json()["name"] == "2026-2"
    # 종료일 당일까지는 그 학기
    today(date(2026, 12, 20))
    assert (await api.get("/semesters/current", headers=auth(USER_A))).json()["name"] == "2026-2"
    # 방학 중: 다가오는 학기
    today(date(2026, 12, 21))
    assert (await api.get("/semesters/current", headers=auth(USER_A))).json()["name"] == "2027-1"
    # 학기 시작 전에도 다가오는 학기
    today(date(2026, 8, 1))
    assert (await api.get("/semesters/current", headers=auth(USER_A))).json()["name"] == "2026-2"
    # 모든 학기가 끝남
    today(date(2027, 6, 21))
    assert (await api.get("/semesters/current", headers=auth(USER_A))).status_code == 404


async def test_current_is_per_user(api, today):
    await api.post("/semesters", json=FALL, headers=auth(USER_A))
    assert (await api.get("/semesters/current", headers=auth(USER_B))).status_code == 404


async def test_list_semesters_newest_first_and_isolated(api):
    assert (await api.get("/semesters", headers=auth(USER_A))).json() == []
    fall = (await api.post("/semesters", json=FALL, headers=auth(USER_A))).json()
    spring = (await api.post("/semesters", json=SPRING, headers=auth(USER_A))).json()
    await api.post("/semesters", json={"name": "B 학기", **{k: FALL[k] for k in ("start_date", "end_date")}},
                   headers=auth(USER_B))

    res = await api.get("/semesters", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == [spring, fall]
    assert [s["name"] for s in (await api.get("/semesters", headers=auth(USER_B))).json()] == ["B 학기"]
    assert (await api.get("/semesters")).status_code == 401
