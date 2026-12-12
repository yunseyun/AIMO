"""부하 계산 순수 함수 — S-03 8번·api-spec 예시 수치."""

import pytest

from app.services.planning_service import compute_load, remaining_minutes, weekly_default_minutes


def test_weekly_default_minutes():
    assert weekly_default_minutes(60, 120) == 540  # 평일 1시간, 주말 2시간 → 9시간
    assert weekly_default_minutes(0, 0) == 0


def test_remaining_spec_example():
    # 완료 / 90분 50% / 120분 미착수 / 90분 미착수 → 45 + 120 + 90 = 255
    tasks = [(60, "done", 100), (90, "partial", 50), (120, "todo", 0), (90, "todo", 0)]
    assert remaining_minutes(tasks) == 255


def test_remaining_excludes_other_statuses_and_rounds_once():
    tasks = [(30, "postponed", 50), (30, "skipped", 0), (30, "done", 100)]
    assert remaining_minutes(tasks) == 0
    # 10분 95% 완료 작업 3개 = 0.5 × 3 = 1.5 → 마지막에 한 번 올림 = 2 (항목별로 올리면 3)
    assert remaining_minutes([(10, "partial", 95)] * 3) == 2
    assert remaining_minutes([(7, "partial", 50)]) == 4  # 3.5 → 4


@pytest.mark.parametrize(
    ("available", "remaining", "expected"),
    [
        (480, 255, dict(usable_minutes=384, overload_minutes=0, over_available_minutes=0, load_status="within", feasible=True)),
        (240, 255, dict(usable_minutes=192, overload_minutes=63, over_available_minutes=15, load_status="needs_adjustment", feasible=False)),
        (240, 165, dict(usable_minutes=192, overload_minutes=0, over_available_minutes=0, load_status="within", feasible=True)),
        (240, 210, dict(usable_minutes=192, overload_minutes=18, over_available_minutes=0, load_status="using_buffer", feasible=True)),
        (240, 192, dict(usable_minutes=192, overload_minutes=0, over_available_minutes=0, load_status="within", feasible=True)),
        (240, 240, dict(usable_minutes=192, overload_minutes=48, over_available_minutes=0, load_status="using_buffer", feasible=True)),
        (0, 0, dict(usable_minutes=0, overload_minutes=0, over_available_minutes=0, load_status="within", feasible=True)),
        (0, 30, dict(usable_minutes=0, overload_minutes=30, over_available_minutes=30, load_status="needs_adjustment", feasible=False)),
        (101, 0, dict(usable_minutes=80, overload_minutes=0, over_available_minutes=0, load_status="within", feasible=True)),  # floor
    ],
)
def test_compute_load(available, remaining, expected):
    got = compute_load(available, remaining, 20)
    assert got.available_minutes == available and got.remaining_minutes == remaining
    assert got.model_dump(include=set(expected)) == expected


def test_compute_load_unknown_availability():
    got = compute_load(None, 120, 20)
    assert got.model_dump() == {
        "available_minutes": None, "usable_minutes": None, "remaining_minutes": 120, "overload_minutes": None,
        "over_available_minutes": None, "load_status": None, "feasible": None,
    }
