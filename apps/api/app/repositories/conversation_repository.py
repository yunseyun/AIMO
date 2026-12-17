from collections.abc import Sequence

from sqlalchemy import delete as sa_delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Message


async def list_conversations(db: AsyncSession, user_id: str) -> Sequence[Conversation]:
    """최근 대화가 먼저 온다."""
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    return (await db.execute(stmt)).scalars().all()


async def get(db: AsyncSession, user_id: str, conversation_id: int) -> Conversation | None:
    stmt = select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_messages(db: AsyncSession, conversation_id: int, limit: int | None = None) -> Sequence[Message]:
    """호출 전에 대화 소유권을 확인한다. limit을 주면 최근 limit개를 오래된 순으로 돌려준다."""
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if limit is None:
        return (await db.execute(stmt.order_by(Message.id))).scalars().all()
    recent = (await db.execute(stmt.order_by(Message.id.desc()).limit(limit))).scalars().all()
    return list(reversed(recent))


async def add(db: AsyncSession, obj) -> None:
    db.add(obj)
    await db.flush()


async def delete(db: AsyncSession, conversation: Conversation) -> None:
    """메시지와 대화를 함께 지운다."""
    await db.execute(sa_delete(Message).where(Message.conversation_id == conversation.id))
    await db.delete(conversation)
    await db.flush()


async def get_agent_state(db: AsyncSession, user_id: str, conversation_id: int):
    stmt = select(Conversation.agent_state, Conversation.state_version).where(
        Conversation.id == conversation_id, Conversation.user_id == user_id,
    )
    return (await db.execute(stmt)).one_or_none()


async def update_agent_state(
    db: AsyncSession, user_id: str, conversation_id: int,
    agent_state: dict, expected_state_version: int,
) -> bool:
    # DB에서 비교와 갱신을 한 문장으로 실행해 lost update를 방지한다.
    stmt = update(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
        Conversation.state_version == expected_state_version,
    ).values(agent_state=agent_state, state_version=Conversation.state_version + 1)
    result = await db.execute(stmt.execution_options(synchronize_session=False))
    return result.rowcount == 1
