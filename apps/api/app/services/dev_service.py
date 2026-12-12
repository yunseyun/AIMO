"""개발·테스트용 고정 시나리오 (conventions.md 테스트 절). 운영에서는 라우트가 등록되지 않는다.

- 목표 '포트폴리오 프로젝트 완성'(+공모전 출품), 월별 결과물 4개
- 이번 주 작업: 유사 서비스 조사 90분(50% 부분 완료) · 핵심 기능 코딩 120분(미완료) · 발표 자료 목차 90분
- 이번 주 가용 시간 8시간 → 팀플로 4시간 (S-03 시나리오: 남은 255분, 조정 필요)
- 명시적 선호 '코딩은 짧게 나눠서'
"""

from datetime import timedelta

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import dev_repository
from app.schemas.goal import GoalCreate
from app.schemas.memory import MemoryCreate
from app.schemas.progress import ProgressIn
from app.schemas.semester import SemesterCreate
from app.services import goal_service, memory_service, planning_service, progress_service, semester_service
from app.utils.time import this_monday_kst


class SeedResult(BaseModel):
    week_start: str
    semester_id: int
    goal_id: int
    task_ids: dict[str, int]
    memory_id: int


async def seed(db: AsyncSession, user_id: str) -> SeedResult:
    week = this_monday_kst()

    async with db.begin():
        await dev_repository.reset_user_data(db, user_id)

    semester = await semester_service.create_semester(db, user_id, SemesterCreate(
        name="데모 학기", start_date=week - timedelta(weeks=12), end_date=week + timedelta(weeks=6, days=6),
    ))
    goal = await goal_service.create_goal(db, user_id, GoalCreate(
        title="포트폴리오 프로젝트 완성",
        description="학기 안에 시연 가능한 프로젝트를 완성하고 공모전에 출품한다.",
        completion_criteria="작동하는 데모와 프로젝트 소개 자료를 완성하고 공모전에 출품",
        deadline=None,
        milestones=[
            {"title": "주제 확정", "month_index": 1, "completion_criteria": "최종 주제 하나와 선정 이유 확정"},
            {"title": "기능 구현", "month_index": 2, "completion_criteria": "핵심 기능을 직접 시연할 수 있음"},
            {"title": "개선", "month_index": 3, "completion_criteria": "사용자 피드백 3건 반영"},
            {"title": "발표 자료", "month_index": 4, "completion_criteria": "발표 자료와 공모전 제출물 완성"},
        ],
        tasks=[
            {"title": "유사 서비스 조사", "est_minutes": 90, "milestone_index": 0,
             "done_criteria": "유사 서비스 3개 비교표 작성", "week_start": week},
            {"title": "핵심 기능 코딩", "est_minutes": 120, "milestone_index": 1,
             "done_criteria": "목표 저장 기능이 화면에서 동작", "week_start": week},
            {"title": "발표 자료 목차", "est_minutes": 90, "milestone_index": 3,
             "done_criteria": "슬라이드 목차 10개 작성", "week_start": week},
        ],
    ))
    roadmap = await goal_service.get_roadmap(db, user_id, goal.id)
    task_ids = {t.title: t.id for m in roadmap.milestones for t in m.tasks}

    await planning_service.put_pattern(db, user_id, weekday_minutes=60, weekend_minutes=120)
    await planning_service.set_availability(db, user_id, week, 480, "user")
    await progress_service.record(db, user_id, task_ids["유사 서비스 조사"], ProgressIn(
        status="partial", percent=50, note="조사 자료의 절반을 정리함",
    ))
    await planning_service.set_availability(db, user_id, week, 240, "chat")

    memory = await memory_service.create_memory(db, user_id, MemoryCreate(
        kind="stated", content="코딩은 짧게 나눠서 추천해 줘", scope="코딩 작업", source="user_message", sample_size=1,
    ))
    return SeedResult(week_start=week.isoformat(), semester_id=semester.id, goal_id=goal.id,
                      task_ids=task_ids, memory_id=memory.id)
