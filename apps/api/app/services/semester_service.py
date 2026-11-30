from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError, NotFoundError
from app.models import Semester
from app.repositories import semester_repository, user_repository
from app.schemas.semester import SemesterCreate
from app.utils.time import today_kst


async def create_semester(db: AsyncSession, user_id: str, data: SemesterCreate) -> Semester:
    async with db.begin():
        # 같은 사용자의 동시 생성으로 겹치는 학기가 생기지 않게 직렬화
        await user_repository.lock_user(db, user_id)
        if await semester_repository.find_overlapping(db, user_id, data.start_date, data.end_date):
            raise ConflictError("기존 학기와 기간이 겹칩니다.")
        return await semester_repository.add(
            db, Semester(user_id=user_id, name=data.name, start_date=data.start_date, end_date=data.end_date)
        )


async def get_current_semester(db: AsyncSession, user_id: str) -> Semester:
    async with db.begin():
        semester = await semester_repository.find_current(db, user_id, today_kst())
    if semester is None:
        raise NotFoundError("설정된 학기가 없습니다.")
    return semester
