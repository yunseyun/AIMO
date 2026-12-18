from collections.abc import Sequence

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AffectedConflictError, ConflictError, NotFoundError
from app.models import Semester
from app.repositories import semester_repository, user_repository
from app.schemas.semester import SemesterCreate, SemesterUpdate
from app.utils.time import today_kst


async def _create_semester_locked(db: AsyncSession, user_id: str, data: SemesterCreate) -> Semester:
    """서비스 내부용. 호출자가 트랜잭션과 사용자 잠금을 소유한다."""
    if await semester_repository.find_overlapping(db, user_id, data.start_date, data.end_date):
        raise ConflictError("기존 학기와 기간이 겹칩니다.")
    return await semester_repository.add(
        db, Semester(user_id=user_id, name=data.name, start_date=data.start_date, end_date=data.end_date)
    )


async def create_semester(db: AsyncSession, user_id: str, data: SemesterCreate) -> Semester:
    async with db.begin():
        # 같은 사용자의 동시 생성으로 겹치는 학기가 생기지 않게 직렬화
        await user_repository.lock_user(db, user_id)
        return await _create_semester_locked(db, user_id, data)


async def list_semesters(db: AsyncSession, user_id: str) -> Sequence[Semester]:
    """지난 학기 리포트를 볼 때 학기를 고르는 용도. 시작일 최신순."""
    async with db.begin():
        return await semester_repository.list_semesters(db, user_id)


async def get_current_semester(db: AsyncSession, user_id: str) -> Semester:
    async with db.begin():
        semester = await semester_repository.find_current(db, user_id, today_kst())
    if semester is None:
        raise NotFoundError("설정된 학기가 없습니다.")
    return semester


async def _update_semester_locked(db: AsyncSession, user_id: str, semester: Semester, data: SemesterUpdate) -> Semester:
    """Existing validation, within a caller-owned transaction/user lock."""
    changes = data.model_dump(exclude_unset=True)
    start = changes.get("start_date", semester.start_date)
    end = changes.get("end_date", semester.end_date)
    if end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "종료일은 시작일과 같거나 늦어야 합니다.")
    if await semester_repository.find_overlapping(db, user_id, start, end, exclude_id=semester.id):
        raise ConflictError("기존 학기와 기간이 겹칩니다.")
    outside = await semester_repository.list_open_tasks_outside(db, semester.id, start, end)
    if outside:
        raise AffectedConflictError(
            "학기 범위를 벗어나는 계획이 있어요. 먼저 조정해 주세요.",
            {
                "milestone_ids": sorted({t.milestone_id for t in outside if t.milestone_id is not None}),
                "task_ids": [t.id for t in outside],
            },
        )
    range_changed = (start, end) != (semester.start_date, semester.end_date)
    for field, value in changes.items():
        setattr(semester, field, value)
    if range_changed:
        await user_repository.bump_plan_version(db, user_id)
    await db.flush()
    return semester


async def update_semester(db: AsyncSession, user_id: str, semester_id: int, data: SemesterUpdate) -> Semester:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        semester = await semester_repository.get(db, user_id, semester_id)
        if semester is None:
            raise NotFoundError("학기를 찾을 수 없습니다.")
        return await _update_semester_locked(db, user_id, semester, data)
