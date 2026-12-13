from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories import user_repository


async def ensure_user(db: AsyncSession, user_id: str) -> None:
    """인증된 Supabase 사용자에 대응하는 AIMO User 행을 보장한다 (첫 요청 시 생성)."""
    async with db.begin():
        if await user_repository.get_user(db, user_id) is not None:
            return
        try:
            async with db.begin_nested():
                await user_repository.add_user(db, user_id)
        except IntegrityError:
            # 같은 사용자의 첫 요청이 동시에 들어와 다른 요청이 먼저 만든 경우
            pass


async def get_me(db: AsyncSession, user_id: str) -> User:
    """현재 사용자. 인증 의존성이 이미 User 행을 만들었으므로 항상 있다."""
    async with db.begin():
        return await user_repository.get_user(db, user_id)
