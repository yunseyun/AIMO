"""개인화 기억 (S-03 10번, service-policy). 진술(stated)과 추론(inferred)을 구분하고,
사용자가 확인·수정·끄기·삭제할 수 있다. 추론 기억은 확인 전까지 추천에 쓰지 않는다."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.models import Memory
from app.repositories import memory_repository
from app.schemas.memory import MemoryCreate, MemoryUpdate

MEMORY_NOT_FOUND = "기억을 찾을 수 없습니다."


async def create_memory(db: AsyncSession, user_id: str, data: MemoryCreate) -> Memory:
    """B2 도구용. 진술 기억은 바로 추천에 쓰이고, 추론 기억은 사용자 확인(confirm) 후에 쓰인다."""
    async with db.begin():
        return await memory_repository.add(db, Memory(user_id=user_id, **data.model_dump()))


async def list_memories(db: AsyncSession, user_id: str) -> Sequence[Memory]:
    """설정 화면용: 꺼 둔 기억도 포함한다."""
    async with db.begin():
        return await memory_repository.list_memories(db, user_id)


async def list_usable_memories(db: AsyncSession, user_id: str) -> Sequence[Memory]:
    """B2 추천용: active이면서, 추론 기억은 last_confirmed_at이 있는 것만."""
    async with db.begin():
        return await memory_repository.list_usable(db, user_id)


async def _get(db: AsyncSession, user_id: str, memory_id: int) -> Memory:
    memory = await memory_repository.get(db, user_id, memory_id)
    if memory is None:
        raise NotFoundError(MEMORY_NOT_FOUND)
    return memory


async def update_memory(db: AsyncSession, user_id: str, memory_id: int, data: MemoryUpdate) -> Memory:
    async with db.begin():
        memory = await _get(db, user_id, memory_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(memory, field, value)
        await db.flush()
        return memory


async def confirm_memory(db: AsyncSession, user_id: str, memory_id: int) -> Memory:
    """사용자가 기억(특히 추론한 패턴)을 확인·채택한다."""
    async with db.begin():
        memory = await _get(db, user_id, memory_id)
        memory.last_confirmed_at = datetime.now(UTC)
        await db.flush()
        return memory


async def delete_memory(db: AsyncSession, user_id: str, memory_id: int) -> None:
    """추천용 기억과 근거 참조(evidence)를 함께 지운다. 원본 대화는 지우지 않는다."""
    async with db.begin():
        await memory_repository.delete(db, await _get(db, user_id, memory_id))
