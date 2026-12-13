"""대화·메시지 저장 (data-model 7번). B2의 /chat은 이 함수들로 대화를 만들고 메시지를 저장한다.
B2는 DB를 직접 수정하지 않는다."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFoundError
from app.models import Conversation, Message
from app.repositories import conversation_repository, memory_repository, proposal_repository, user_repository
from app.schemas.conversation import MessageCreate
from app.services.proposal_service import PROPOSAL_NOT_FOUND

CONVERSATION_NOT_FOUND = "대화를 찾을 수 없습니다."
TITLE_MAX = 40


async def _owned(db: AsyncSession, user_id: str, conversation_id: int) -> Conversation:
    conv = await conversation_repository.get(db, user_id, conversation_id)
    if conv is None:
        raise NotFoundError(CONVERSATION_NOT_FOUND)
    return conv


async def start_conversation(db: AsyncSession, user_id: str) -> Conversation:
    """B2용. `/chat`에서 conversation_id가 null이면 새 대화를 만든다."""
    async with db.begin():
        conv = Conversation(user_id=user_id)
        await conversation_repository.add(db, conv)
        return conv


async def get_conversation(db: AsyncSession, user_id: str, conversation_id: int) -> Conversation:
    """B2용. 요청한 conversation_id가 이 사용자의 대화인지 확인한다. 아니면 404."""
    async with db.begin():
        return await _owned(db, user_id, conversation_id)



async def _add_message(
    db: AsyncSession,
    conv: Conversation,
    data: MessageCreate,
) -> Message:

    msg = Message(
        conversation_id=conv.id,
        role=data.role,
        content=data.content,
        ui_blocks=[
            b.model_dump()
            for b in data.ui_blocks
        ],
    )

    await conversation_repository.add(db, msg)

    if conv.title is None and data.role == "user":
        conv.title = (
            data.content.strip()
            .replace("\n", " ")[:TITLE_MAX]
        )

    conv.updated_at = datetime.now(UTC)

    await db.flush()

    return msg


async def add_message(
    db: AsyncSession,
    user_id: str,
    conversation_id: int,
    data: MessageCreate,
) -> Message:

    async with db.begin():

        conv = await _owned(
            db,
            user_id,
            conversation_id,
        )

        return await _add_message(
            db,
            conv,
            data,
        )


async def save_chat_turn(
    db: AsyncSession,
    user_id: str,
    conversation_id: int | None,
    *,
    user_content: str,
    assistant_content: str,
) -> Message:

    user_data = MessageCreate(
        role="user",
        content=user_content,
        ui_blocks=[],
    )

    assistant_data = MessageCreate(
        role="assistant",
        content=assistant_content,
        ui_blocks=[],
    )

    async with db.begin():

        if conversation_id is None:

            conv = Conversation(
                user_id=user_id,
            )

            await conversation_repository.add(
                db,
                conv,
            )

        else:

            conv = await _owned(
                db,
                user_id,
                conversation_id,
            )

        await _add_message(
            db,
            conv,
            user_data,
        )

        assistant_message = await _add_message(
            db,
            conv,
            assistant_data,
        )

        return assistant_message


async def list_conversations(db: AsyncSession, user_id: str) -> Sequence[Conversation]:
    async with db.begin():
        return await conversation_repository.list_conversations(db, user_id)


async def list_messages(
    db: AsyncSession, user_id: str, conversation_id: int, limit: int | None = None
) -> Sequence[Message]:
    """대화 기록. B2가 맥락용으로 최근 메시지만 필요하면 limit을 준다 (오래된 순으로 반환)."""
    async with db.begin():
        conv = await _owned(db, user_id, conversation_id)
        return await conversation_repository.list_messages(db, conv.id, limit)


async def set_pending_proposal(
    db: AsyncSession, user_id: str, conversation_id: int, proposal_id: int | None
) -> Conversation:
    """B2용. 이 대화에서 확인 중인 조정안을 가리킨다. 승인·거절이 끝나면 None으로 해제한다.
    다른 사용자의 조정안이면 404."""
    async with db.begin():
        conv = await _owned(db, user_id, conversation_id)
        if proposal_id is not None and await proposal_repository.get(db, user_id, proposal_id) is None:
            raise NotFoundError(PROPOSAL_NOT_FOUND)
        conv.pending_proposal_id = proposal_id
        await db.flush()
        return conv


def _proposal_ids(conv: Conversation, messages: Sequence[Message]) -> set[int]:
    ids = {conv.pending_proposal_id} if conv.pending_proposal_id is not None else set()
    for m in messages:
        for block in m.ui_blocks:
            pid = block.get("ref", {}).get("proposal_id")
            if isinstance(pid, int):
                ids.add(pid)
    return ids


async def delete_conversation(db: AsyncSession, user_id: str, conversation_id: int) -> None:
    """대화와 소속 메시지를 지운다 (PR #21 초안).
    - 기억은 남기고, 이 대화의 메시지를 가리키던 근거(evidence)만 제거한다 (원본 대화 삭제와 기억 삭제는 별도 동작).
    - 이 대화에서 확인 중이던 pending 조정안은 rejected로 닫는다 (승인 카드를 다시 볼 곳이 없다).
    - 목표·작업·실행 기록·승인된 조정안은 그대로 둔다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        messages = await conversation_repository.list_messages(db, conv.id)
        message_ids = {m.id for m in messages}

        now = datetime.now(UTC)
        for pid in _proposal_ids(conv, messages):
            p = await proposal_repository.get(db, user_id, pid)
            if p is not None and p.status == "pending":
                p.status, p.decided_at = "rejected", now

        for memory in await memory_repository.list_memories(db, user_id):
            kept = [e for e in memory.evidence if e.get("message_id") not in message_ids]
            if len(kept) != len(memory.evidence):
                memory.evidence = kept

        conv.pending_proposal_id = None
        await db.flush()
        await conversation_repository.delete(db, conv)
