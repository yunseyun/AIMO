from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


async def get_user(db: AsyncSession, user_id: str) -> User | None:
    return await db.get(User, user_id)


async def add_user(db: AsyncSession, user_id: str) -> User:
    user = User(id=user_id)
    db.add(user)
    await db.flush()
    return user


async def lock_user(db: AsyncSession, user_id: str) -> None:
    """사용자 단위 직렬화 (PostgreSQL: 행 잠금, SQLite: 무시됨). 트랜잭션 안에서 호출한다."""
    await db.execute(select(User.id).where(User.id == user_id).with_for_update())
