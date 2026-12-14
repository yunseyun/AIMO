"""실제 서비스 백엔드와 연결되는 AI Agent 도구."""

from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.async_bridge import call_async_service
from app.schemas.task import TaskOut
from app.services import task_service, planning_service


# ==================================================
# 1. 비동기 주간 작업 조회
# ==================================================

async def _get_weekly_tasks(
    db: AsyncSession,
    user_id: str,
    week_start: str,
) -> dict[str, Any]:
    """실제 DB에서 주간 작업을 조회한다."""

    tasks = await task_service.list_tasks(
        db,
        user_id,
        week_start=date.fromisoformat(week_start),
    )

    # 서비스 백엔드의 공통 스키마 사용
    task_data = [
        TaskOut.model_validate(task).model_dump(mode="json")
        for task in tasks
    ]

    return {
        "week_start": week_start,
        "tasks": task_data,
        "total_minutes": sum(
            task.est_minutes for task in tasks
        ),
        "remaining_minutes": planning_service.remaining_minutes(
            (
                task.est_minutes,
                task.status,
                task.progress_percent,
            )
            for task in tasks
        ),
        "mock": False,
    }


# ==================================================
# 2. 동기 AI Agent 연결
# ==================================================

def get_weekly_tasks(
    *,
    db: AsyncSession,
    user_id: str,
    week_start: str,
) -> dict[str, Any]:
    """동기 AI에서 비동기 작업 조회 서비스를 호출한다."""

    return call_async_service(
        _get_weekly_tasks,
        db,
        user_id,
        week_start,
    )
