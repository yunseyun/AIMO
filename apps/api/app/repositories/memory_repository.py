from collections.abc import Sequence

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Memory


async def list_memories(db: AsyncSession, user_id: str) -> Sequence[Memory]:
    stmt = select(Memory).where(Memory.user_id == user_id).order_by(Memory.id)
    return (await db.execute(stmt)).scalars().all()


async def list_usable(db: AsyncSession, user_id: str) -> Sequence[Memory]:
    """추천에 쓸 수 있는 기억: 켜져 있고, 추론 기억이면 사용자 확인을 거친 것."""
    stmt = (
        select(Memory)
        .where(
            Memory.user_id == user_id,
            Memory.status == "active",
            or_(Memory.kind == "stated", Memory.last_confirmed_at.is_not(None)),
        )
        .order_by(Memory.id)
    )
    return (await db.execute(stmt)).scalars().all()


async def get(db: AsyncSession, user_id: str, memory_id: int) -> Memory | None:
    stmt = select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def add(db: AsyncSession, memory: Memory) -> Memory:
    db.add(memory)
    await db.flush()
    return memory


async def delete(db: AsyncSession, memory: Memory) -> None:
    await db.delete(memory)
    await db.flush()
