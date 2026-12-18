"""개인화 기억 (S-03 10번, service-policy). 진술(stated)과 추론(inferred)을 구분하고,
사용자가 확인·수정·끄기·삭제할 수 있다. 추론 기억은 확인 전까지 추천에 쓰지 않는다."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.models import Memory
from app.repositories import memory_repository, user_repository
from app.agents.learner import usable_preferences, qualitative_pattern
from app.schemas.memory import MemoryCreate, MemoryUpdate

MEMORY_NOT_FOUND = "기억을 찾을 수 없습니다."


async def create_memory(db: AsyncSession, user_id: str, data: MemoryCreate) -> Memory:
    """B2 도구용. 진술 기억은 바로 추천에 쓰이고, 추론 기억은 사용자 확인(confirm) 후에 쓰인다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await create_memory_locked(db, user_id, data)


async def _recommendation_preferences(db, user_id):
    return usable_preferences(await memory_repository.list_usable(db, user_id))


async def _invalidate_if_changed(db, user_id, before):
    await db.flush()
    if before != await _recommendation_preferences(db, user_id):
        await user_repository.bump_plan_version(db, user_id)


async def create_memory_locked(db, user_id, data: MemoryCreate) -> Memory:
    before = await _recommendation_preferences(db, user_id)
    memory = await memory_repository.add(db, Memory(user_id=user_id, **data.model_dump()))
    await _invalidate_if_changed(db, user_id, before)
    return memory


async def list_memories_locked(db, user_id):
    return await memory_repository.list_memories(db, user_id)


async def list_usable_memories_locked(db, user_id):
    return await memory_repository.list_usable(db, user_id)


async def list_memories(db: AsyncSession, user_id: str) -> Sequence[Memory]:
    """설정 화면용: 꺼 둔 기억도 포함한다."""
    async with db.begin():
        return await list_memories_locked(db, user_id)


async def list_usable_memories(db: AsyncSession, user_id: str) -> Sequence[Memory]:
    """B2 추천용: active이면서, 추론 기억은 last_confirmed_at이 있는 것만."""
    async with db.begin():
        return await list_usable_memories_locked(db, user_id)


async def _get(db: AsyncSession, user_id: str, memory_id: int) -> Memory:
    memory = await memory_repository.get(db, user_id, memory_id)
    if memory is None:
        raise NotFoundError(MEMORY_NOT_FOUND)
    return memory


async def update_memory_locked(db, user_id, memory_id, data: MemoryUpdate) -> Memory:
    memory = await _get(db, user_id, memory_id)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if getattr(memory, k) != v}
    if changes:
        before = await _recommendation_preferences(db, user_id)
        for field, value in changes.items():
            setattr(memory, field, value)
        # 수정한 추론은 이전 확인을 상속하지 않는다.
        if memory.kind == 'inferred' and {'content', 'scope'}.intersection(changes):
            memory.last_confirmed_at = None
        await _invalidate_if_changed(db, user_id, before)
    return memory


async def update_memory(db: AsyncSession, user_id: str, memory_id: int, data: MemoryUpdate) -> Memory:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await update_memory_locked(db, user_id, memory_id, data)


async def confirm_memory_locked(db, user_id, memory_id) -> Memory:
    memory = await _get(db, user_id, memory_id)
    if memory.last_confirmed_at is None:
        before = await _recommendation_preferences(db, user_id)
        memory.last_confirmed_at = datetime.now(UTC)
        await _invalidate_if_changed(db, user_id, before)
    return memory


async def confirm_memory(db: AsyncSession, user_id: str, memory_id: int) -> Memory:
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        return await confirm_memory_locked(db, user_id, memory_id)


async def delete_memory_locked(db, user_id, memory_id) -> None:
    before = await _recommendation_preferences(db, user_id)
    await memory_repository.delete(db, await _get(db, user_id, memory_id))
    await _invalidate_if_changed(db, user_id, before)


async def delete_memory(db: AsyncSession, user_id: str, memory_id: int) -> None:
    """추천용 기억과 근거 참조를 삭제. 원본 대화는 별도."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        await delete_memory_locked(db, user_id, memory_id)


async def describe_patterns_locked(db, user_id, today):
    events = await memory_repository.latest_pattern_events(db, user_id, today - timedelta(days=27), today)
    return qualitative_pattern(events)
