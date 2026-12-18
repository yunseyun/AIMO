"""B1: 실제 DB 기반 계획 스냅샷 및 최초 목표 확정 검증."""
from datetime import date, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.errors import ConflictError
from app.repositories import semester_repository, user_repository
from app.schemas.goal_onboarding import GoalOnboardingDraft, GoalPlanningSnapshot, PlanningWeek
from app.services import planning_service, memory_service
from app.agents.learner import usable_preferences


PLAN_START_OUT_OF_SEMESTER = "계획 시작일이 학기 기간을 벗어났어요."


async def _snapshot_locked(db: AsyncSession, user_id: str, today: date,
                           plan_start: date | None = None) -> GoalPlanningSnapshot | None:
    """현재 학기에서 계획할 2주(기준 주와 다음 주)의 부하 스냅샷.

    기준일은 max(오늘, 학기 시작일, plan_start)다. plan_start를 생략하면 기존과 같고,
    과거 날짜는 오늘로 맞춰진다. 학기 종료일 이후면 ConflictError(409)다.
    """
    semester = await semester_repository.find_current(db, user_id, today)
    if semester is None:
        return None
    reference = max(today, semester.start_date, plan_start or today)
    if reference > semester.end_date:
        raise ConflictError(PLAN_START_OUT_OF_SEMESTER)
    monday = reference - timedelta(days=reference.weekday())
    weeks = []
    for week in (monday, monday + timedelta(days=7)):
        if week > semester.end_date:
            break
        figures, availability = await planning_service.load_figures(db, user_id, week)
        weeks.append(PlanningWeek(week_start=week, available_minutes=figures.available_minutes,
                                  availability_confirmed=availability.confirmed if availability else None,
                                  remaining_minutes=figures.remaining_minutes))
    return GoalPlanningSnapshot(semester_id=semester.id, semester_start=semester.start_date,
        semester_end=semester.end_date, reference_date=reference,
        plan_version=await user_repository.get_plan_version(db, user_id),
        buffer_percent=get_settings().planning_buffer_percent, weeks=weeks,
        preferences=usable_preferences(await memory_service.list_usable_memories_locked(db, user_id)))


async def get_snapshot(db: AsyncSession, user_id: str, today: date,
                       plan_start: date | None = None) -> GoalPlanningSnapshot | None:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await _snapshot_locked(db, user_id, today, plan_start)


def assess(draft: GoalOnboardingDraft) -> tuple[list[dict], list[str]]:
    """실제 B1 부하 규칙으로 신규 목표 전체 작업을 합산한다."""
    snapshot = draft.snapshot
    totals = {week.week_start: 0 for week in snapshot.weeks}
    reasons = []
    if draft.requires_separate_confirmation:
        reasons.append("별도 목표·기존 작업·가용 시간 변경 제안을 먼저 확인해 주세요.")
    for goal in draft.goals:
        if goal.deadline is not None and goal.deadline < snapshot.reference_date:
            reasons.append("목표 기한을 다시 확인해 주세요.")
        end = min(goal.deadline or snapshot.semester_end, snapshot.semester_end)
        for task in goal.tasks:
            if task.week_start not in totals or task.week_start > end:
                reasons.append("작업 주차가 계획 범위를 벗어났어요.")
            else:
                totals[task.week_start] += task.est_minutes
    weekly = []
    for week in snapshot.weeks:
        figures = planning_service.compute_load(week.available_minutes,
            week.remaining_minutes + totals[week.week_start], snapshot.buffer_percent)
        weekly.append({"week_start": week.week_start.isoformat(),
                       "availability_confirmed": week.availability_confirmed,
                       "new_minutes": totals[week.week_start], **figures.model_dump(mode="json")})
        if week.availability_confirmed is not True or week.available_minutes is None:
            reasons.append(f"{week.week_start} 주의 가용 시간을 확인해 주세요.")
        elif not figures.feasible:
            reasons.append(f"{week.week_start} 주의 작업량이 가용 시간을 초과해요.")
    return weekly, list(dict.fromkeys(reasons))


async def validate_locked(db: AsyncSession, user_id: str, draft: GoalOnboardingDraft, today: date) -> None:
    # 초안의 기준일을 시작일로 넘겨 같은 범위로 다시 계산한다. 그사이 기준일이 지났으면 범위가 달라져 409다.
    try:
        latest = await _snapshot_locked(db, user_id, today, draft.snapshot.reference_date)
    except ConflictError:
        latest = None
    if latest != draft.snapshot:
        raise ConflictError("학기 또는 가용 시간·기존 계획이 변경되었습니다. 계획을 다시 생성해 주세요.")
    _, reasons = assess(draft)
    if reasons:
        raise ConflictError(" ".join(reasons))
