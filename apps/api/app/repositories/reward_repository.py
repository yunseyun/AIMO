from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RewardTarget, RewardTransaction


async def get_or_create_target(db: AsyncSession, user_id: str, reward_type: str, target_id: int) -> RewardTarget:
    """호출 전에 사용자 행을 잠근다 (같은 대상의 동시 생성 방지)."""
    stmt = select(RewardTarget).where(RewardTarget.reward_type == reward_type, RewardTarget.target_id == target_id)
    target = (await db.execute(stmt)).scalar_one_or_none()
    if target is None:
        target = RewardTarget(user_id=user_id, reward_type=reward_type, target_id=target_id)
        db.add(target)
        await db.flush()
    return target


async def has_transaction(db: AsyncSession, target_id: int, cause: str) -> bool:
    stmt = select(RewardTransaction.id).where(
        RewardTransaction.reward_target_id == target_id, RewardTransaction.cause == cause
    )
    return (await db.execute(stmt)).first() is not None


async def add_transaction(db: AsyncSession, tx: RewardTransaction) -> None:
    db.add(tx)
    await db.flush()


async def list_history(db: AsyncSession, user_id: str) -> Sequence[tuple[RewardTransaction, RewardTarget]]:
    """최근 거래가 먼저 온다."""
    stmt = (
        select(RewardTransaction, RewardTarget)
        .join(RewardTarget, RewardTransaction.reward_target_id == RewardTarget.id)
        .where(RewardTarget.user_id == user_id)
        .order_by(RewardTransaction.id.desc())
    )
    return (await db.execute(stmt)).all()
