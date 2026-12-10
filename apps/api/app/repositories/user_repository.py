from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


async def get_user(db: AsyncSession, user_id: str) -> User | None:
    return await db.get(User, user_id)


async def add_user(db: AsyncSession, user_id: str) -> User:
    user = User(id=user_id)
    db.add(user)
    await db.flush()
    return user
