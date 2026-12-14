
"""B2-02 개발 및 테스트용 Mock 도구."""

from typing import Any
from app.schemas.task import TaskOut


# ==================================================
# 1. 주간 작업 조회
# ==================================================


def get_weekly_tasks(
    *,
    user_id: str,
    week_start: str,
) -> dict[str, Any]:
    """서비스 백엔드의 작업 스키마를 사용하는 Mock 조회 도구."""

    tasks = [
        TaskOut(
            id=1,
            goal_id=1,
            milestone_id=None,
            title="논문 읽기",
            est_minutes=60,
            done_criteria="논문 한 편 읽기 완료",
            week_start=week_start,
            status="todo",
            progress_percent=0,
        ),
        TaskOut(
            id=2,
            goal_id=1,
            milestone_id=None,
            title="프로젝트 개발",
            est_minutes=120,
            done_criteria="계획된 개발 작업 완료",
            week_start=week_start,
            status="todo",
            progress_percent=0,
        ),
    ]

    return {
        "week_start": week_start,
        "tasks": [
            task.model_dump(mode="json")
            for task in tasks
        ],
        "total_minutes": sum(
            task.est_minutes for task in tasks
        ),
        "remaining_minutes": 180,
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
