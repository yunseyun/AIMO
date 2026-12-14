from sqlalchemy import select, update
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


async def bump_plan_version(db: AsyncSession, user_id: str) -> None:
    """작업 배정·예상 시간·진행률·가용 시간이 바뀌면 계획 버전을 1 올린다 (재계획 충돌 검사용)."""
    await db.execute(update(User).where(User.id == user_id).values(plan_version=User.plan_version + 1))


async def get_plan_version(db: AsyncSession, user_id: str) -> int:
    return (await db.execute(select(User.plan_version).where(User.id == user_id))).scalar_one()
