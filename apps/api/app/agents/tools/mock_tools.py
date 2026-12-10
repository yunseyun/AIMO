
"""B2-02 개발 및 테스트용 Mock 도구."""

from typing import Any


# ==================================================
# 1. 주간 작업 조회
# ==================================================

def get_weekly_tasks(
    *,
    user_id: str,
    week_start: str,
) -> dict[str, Any]:
    """가상의 주간 작업 목록을 반환한다."""

    return {
        "week_start": week_start,
        "tasks": [
            {
                "id": 1,
                "title": "논문 읽기",
                "estimate_minutes": 60,
                "status": "todo",
            },
            {
                "id": 2,
                "title": "프로젝트 개발",
                "estimate_minutes": 120,
                "status": "todo",
            },
        ],
        "total_minutes": 180,
        "mock": True,
    }


# ==================================================
# 2. 주간 가용 시간 변경
# ==================================================

def set_weekly_availability(
    *,
    user_id: str,
    week_start: str,
    available_minutes: int,
) -> dict[str, Any]:
    """주간 가용 시간 변경을 가상으로 처리한다."""

    return {
        "week_start": week_start,
        "available_minutes": available_minutes,
        "mock": True,
        "persisted": False,
    }


# ==================================================
# 3. 재계획 적용
# ==================================================

def apply_plan_change(
    *,
    user_id: str,
    proposal_id: int,
) -> dict[str, Any]:
    """재계획 적용을 가상으로 처리한다."""

    return {
        "proposal_id": proposal_id,
        "mock": True,
        "persisted": False,
    }
