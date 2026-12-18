"""대화·메시지 저장 (data-model 7번). B2의 /chat은 이 함수들로 대화를 만들고 메시지를 저장한다.
B2는 DB를 직접 수정하지 않는다."""

from collections.abc import Sequence
from copy import deepcopy
import re
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import ValidationError

from app.errors import ConflictError, NotFoundError
from app.models import Conversation, Message
from app.repositories import conversation_repository, memory_repository, proposal_repository, semester_repository, user_repository
from app.schemas.conversation import AgentStateOut, MessageCreate, UiBlock
from app.services.proposal_service import PROPOSAL_NOT_FOUND
from app.schemas.semester import SemesterCreate
from app.services import semester_service, onboarding_draft_service as drafts
from app.utils.time import today_kst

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
            b.model_dump(mode="json")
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


async def get_agent_state(
    db: AsyncSession, user_id: str, conversation_id: int,
) -> AgentStateOut:
    """소유권 확인 및 수집 상태 스냅샷. LLM 호출 동안 트랜잭션을 유지하지 않는다."""
    async with db.begin():
        row = await conversation_repository.get_agent_state(db, user_id, conversation_id)
        if row is None:
            raise NotFoundError(CONVERSATION_NOT_FOUND)
        return AgentStateOut(agent_state=deepcopy(row.agent_state), state_version=row.state_version)


async def save_chat_turn(
    db: AsyncSession,
    user_id: str,
    conversation_id: int | None,
    *,
    user_content: str,
    assistant_content: str,
    assistant_ui_blocks: list[UiBlock] | None = None,
    agent_state: dict | None = None,
    expected_state_version: int | None = None,
    followup_enabled: bool = False,
    collecting_answer: bool = False,
) -> Message:
    # 상태를 쓰는 호출만 버전 검증을 요구한다. 기존 텍스트 전용 호출은 호환된다.
    if (agent_state is None) != (expected_state_version is None):
        raise ValueError("상태와 기준 버전을 함께 전달해야 합니다.")
    if expected_state_version is not None and (
        type(expected_state_version) is not int or expected_state_version < 0
        or (conversation_id is None and expected_state_version != 0)
    ):
        raise ValueError("대화 상태 버전이 올바르지 않습니다.")

    if agent_state is not None:
        agent_state = drafts.normalize(agent_state, assistant_ui_blocks or [])

    user_data = MessageCreate(
        role="user",
        content=user_content,
        ui_blocks=[],
    )

    assistant_data = MessageCreate(
        role="assistant",
        content=assistant_content,
        ui_blocks=assistant_ui_blocks or [],
    )

    async with db.begin():
        if followup_enabled or agent_state is not None:
            await user_repository.lock_user(db, user_id)

        if conversation_id is None:

            conv = Conversation(
                user_id=user_id,
            )

            await conversation_repository.add(
                db,
                conv,
            )

        else:
            # 갱신을 먼저 실행해 버전을 원자적으로 비교하고 행을 잠근다.
            # 불일치 또는 타인 대화는 메시지를 쓰기 전에 차단한다.
            if agent_state is not None:
                changed = await conversation_repository.update_agent_state(
                    db, user_id, conversation_id, agent_state, expected_state_version,
                )
                if not changed:
                    await _owned(db, user_id, conversation_id)
                    raise ConflictError("대화 상태가 변경되었습니다. 다시 시도해 주세요.")
            conv = await _owned(db, user_id, conversation_id)

        if conversation_id is None and agent_state is not None:
            conv.agent_state = agent_state
            conv.state_version = 1

        await _add_message(
            db,
            conv,
            user_data,
        )

        if followup_enabled:
            assistant_data.content = await _append_followup_locked(
                db, user_id, conv.id, assistant_data.content, collecting_answer=collecting_answer,
            )
        assistant_message = await _add_message(
            db,
            conv,
            assistant_data,
        )

        if agent_state is not None:
            await drafts.sync(db, conv.id, agent_state, assistant_message)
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
        from app.repositories import onboarding_draft_repository
        await onboarding_draft_repository.delete_for_conversation(db, conv.id)
        await conversation_repository.delete(db, conv)


async def _append_followup_locked(db, user_id, conversation_id, content, *, collecting_answer=False, payload=None):
    from app.services import onboarding_followup_service
    from app.repositories import onboarding_followup_repository
    current, events, question = await onboarding_followup_service.prepare_locked(
        db, user_id, today_kst(), collecting_answer=collecting_answer or (
            payload is not None and payload.get("semester_collection") is not None
        ),
    )
    if events:
        if current is None and payload is not None:
            payload.setdefault("schema_version", 1)
            if payload.get("semester_collection") is None:
                payload["semester_collection"] = {}
            payload.update(goal_context={}, goal_draft=None, goal_semester_id=None, semester_review=None)
        await onboarding_followup_repository.record(db, user_id, conversation_id, events)
        return content + "\n\n" + question
    return content


async def start_onboarding_chat(
    db: AsyncSession, user_id: str, conversation_id: int | None, *,
    request_id: str, question: str | None, followup_enabled: bool = False,
) -> tuple[int, Message | None]:
    """초기 학기 수집용 assistant-only 메시지. 사용자별 잠금 및 기존 상태 CAS.

    최초 시작 요청의 재시도를 지원한다. 전체 후속 이벤트/요청 원장은 별도 구현 대상.
    """
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        if conversation_id is not None:
            await _owned(db, user_id, conversation_id)
        conversations = await conversation_repository.list_conversations(db, user_id)
        for conv in conversations:
            followup_msg_id = conv.agent_state.get("followup_start_requests", {}).get(request_id)
            if followup_msg_id is not None:
                if conversation_id is not None and conv.id != conversation_id:
                    raise ConflictError("시작 요청 ID가 다른 대화에 사용되었습니다.")
                msg = await db.get(Message, followup_msg_id)
                if msg is None or msg.conversation_id != conv.id or msg.role != "assistant":
                    raise ConflictError("시작 응답을 복원할 수 없습니다.")
                return conv.id, msg
            if conv.agent_state.get("start_request_id") == request_id:
                if conversation_id is not None and conv.id != conversation_id:
                    raise ConflictError("시작 요청 ID가 다른 대화에 사용되었습니다.")
                message_id = conv.agent_state.get("start_message_id")
                msg = await db.get(Message, message_id) if message_id else None
                return conv.id, msg
        if followup_enabled:
            from app.services import onboarding_followup_service
            from app.repositories import onboarding_followup_repository
            from app.agents.semester_setting import FIRST_QUESTION
            current, events, followup = await onboarding_followup_service.prepare_locked(db, user_id, today_kst())
            question = FIRST_QUESTION if current is None else None
            if events:
                conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else None
                if conv is None and current is None:
                    conv = next((c for c in conversations if c.agent_state.get("semester_collection") is not None), None)
                new = conv is None
                if new:
                    conv = Conversation(user_id=user_id)
                    await conversation_repository.add(db, conv)
                state = deepcopy(conv.agent_state)
                state.setdefault("schema_version", 1)
                if current is None:
                    if state.get("semester_collection") is None:
                        state["semester_collection"] = {}
                    else:
                        raw = state["semester_collection"]
                        missing = [label for key, label in (("name", "학기 이름"), ("start_date", "시작일"), ("end_date", "종료일")) if raw.get(key) is None]
                        followup = followup.removesuffix(FIRST_QUESTION).rstrip() + " " + (
                            f"이미 입력한 정보는 유지했어요. {', '.join(missing)}을 이어서 알려주세요." if missing
                            else "이미 입력한 학기 정보를 유지했어요. 최신 학기 초안을 확인하거나 기간을 다시 알려주세요."
                        )
                    state.update(goal_context={}, goal_draft=None, goal_semester_id=None, semester_review=None)
                else:
                    if state.get("goal_semester_id") not in (None, current.id) or (
                        state.get("goal_semester_id") is None and not state.get("goal_draft")
                    ) or (
                        state.get("goal_draft") and state["goal_draft"]["snapshot"]["semester_id"] != current.id
                    ):
                        state.update(goal_context={}, goal_draft=None)
                    state.update(semester_collection=None, goal_semester_id=current.id)
                msg = await _add_message(db, conv, MessageCreate(role="assistant", content=followup))
                state.setdefault("followup_start_requests", {})[request_id] = msg.id
                if new:
                    conv.agent_state = state
                    conv.state_version = 1
                elif not await conversation_repository.update_agent_state(db, user_id, conv.id, state, conv.state_version):
                    raise ConflictError("대화 상태가 변경되었습니다. 다시 시도해 주세요.")
                await drafts.sync(db, conv.id, state, msg)
                await onboarding_followup_repository.record(db, user_id, conv.id, events)
                return conv.id, msg
        if conversation_id is None and question is not None:
            # 이미 수집 중인 대화가 있으면 새 대화/인사를 만들지 않는다.
            for conv in conversations:
                if conv.agent_state.get("semester_collection") is not None:
                    return conv.id, None
        conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else Conversation(user_id=user_id)
        new = conversation_id is None
        if new:
            await conversation_repository.add(db, conv)
        state = deepcopy(conv.agent_state)
        if state.get("start_request_id") is not None or state.get("semester_collection") is not None:
            return conv.id, None
        state.setdefault("schema_version", 1)
        state["start_request_id"] = request_id
        if question is not None:
            state["semester_collection"] = {}
        # 기존 대화는 상태 갱신을 비교하고 행 잠금을 획득한 후 메시지를 추가한다.
        if not new:
            changed = await conversation_repository.update_agent_state(db, user_id, conv.id, state, conv.state_version)
            if not changed:
                raise ConflictError("대화 상태가 변경되었습니다. 다시 시도해 주세요.")
        msg = None
        if question is not None:
            msg = await _add_message(db, conv, MessageCreate(role="assistant", content=question))
            state["start_message_id"] = msg.id
        if new:
            conv.agent_state = state
            conv.state_version = 1
        else:
            # 같은 트랜잭션에서 잠금 상태로 메시지 ID만 반영한다.
            if msg is not None:
                from sqlalchemy import update
                await db.execute(update(Conversation).where(Conversation.id == conv.id).values(agent_state=state).execution_options(synchronize_session=False))
        await drafts.sync(db, conv.id, state, msg)
        return conv.id, msg


async def confirm_semester_draft(
    db: AsyncSession, user_id: str, conversation_id: int, draft_id: str, *, user_content: str,
) -> Message:
    """원장 초안을 확정하고 학기·메시지·대화 상태·원장을 한 트랜잭션으로 저장한다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        state = deepcopy(conv.agent_state)
        version = conv.state_version
        receipts = state.get("semester_confirmations", {})
        ledger = await drafts.require(db, conv, draft_id, "semester", allow_saved=True)
        if ledger.status == "saved":
            return await drafts.receipt(db, ledger)
        review = ledger.payload if ledger.semester_id is not None else None
        if review:
            from app.schemas.semester import SemesterUpdate
            current = await semester_repository.find_current(db, user_id, today_kst())
            if current is None or current.id != review["semester_id"] or _semester_values(current) != review["base"]:
                raise ConflictError("학기 정보가 변경되었습니다. 다시 확인해 주세요.")
            data = SemesterCreate.model_validate(review["proposed"])
            if data.end_date < today_kst():
                raise ConflictError("이미 종료된 기간으로 변경할 수 없습니다.")
            if review["base"] != review["proposed"]:
                await semester_service._update_semester_locked(db, user_id, current,
                    SemesterUpdate.model_validate(review["proposed"]))
                # 이름만 바뀌면 기존 목표 수집 상태를 유지한다.
                if any(review["base"][key] != review["proposed"][key] for key in ("start_date", "end_date")):
                    await user_repository.bump_plan_version(db, user_id)
                    state.update(goal_context={}, goal_draft=None, goal_semester_id=current.id)
            block = UiBlock(type="semester_card", ref={"draft_id": draft_id, "status": "saved", "semester_id": current.id})
            await _add_message(db, conv, MessageCreate(role="user", content=user_content))
            msg = await _add_message(db, conv, MessageCreate(role="assistant",
                content="학기 정보를 확인했어요. 기존 목표는 유지할게요. 새로운 목표가 있다면 알려주세요!", ui_blocks=[block]))
            state.update(semester_review=None, semester_collection=None,
                         semester_confirmations={**receipts, draft_id: msg.id})
            if not await conversation_repository.update_agent_state(db, user_id, conv.id, state, version):
                raise ConflictError("대화 상태가 변경되었습니다. 최신 카드를 확인해 주세요.")
            await drafts.sync(db, conv.id, state, msg, decision=(draft_id, "saved"))
            return msg
        draft = ledger.payload
        if not isinstance(draft, dict) or draft.get("draft_id") != draft_id:
            raise ConflictError("현재 확정 가능한 학기 초안이 아닙니다. 최신 카드를 확인해 주세요.")
        try:
            data = SemesterCreate.model_validate({key: draft.get(key) for key in ("name", "start_date", "end_date")})
        except ValidationError:
            raise ConflictError("학기 초안 정보가 올바르지 않습니다.") from None
        today = today_kst()
        if data.end_date < today:
            raise ConflictError("학기 기간이 이미 종료되었습니다. 새 학기 정보를 알려주세요.")
        current = await semester_repository.find_current(db, user_id, today)
        if current is not None:
            # 다른 대화/기존 설정에서 같은 학기를 먼저 생성한 경우 재사용한다.
            if (current.name, current.start_date, current.end_date) != (data.name, data.start_date, data.end_date):
                raise ConflictError("현재 학기 정보가 변경되었습니다. 새 학기 정보를 확인해 주세요.")
            semester = current
        else:
            semester = await semester_service._create_semester_locked(db, user_id, data)
        block = UiBlock(type="semester_card", ref={"draft_id": draft_id, "status": "saved", "semester_id": semester.id})
        await _add_message(db, conv, MessageCreate(role="user", content=user_content))
        msg = await _add_message(db, conv, MessageCreate(
            role="assistant", content="학기 정보를 저장했어요. 이번 학기나 방학에 이루고 싶은 목표를 알려주세요!", ui_blocks=[block],
        ))
        state["semester_collection"] = None
        state["semester_review"] = None
        state.update(goal_context={}, goal_draft=None, goal_semester_id=semester.id)
        state["semester_confirmations"] = {**receipts, draft_id: msg.id}
        if not await conversation_repository.update_agent_state(db, user_id, conv.id, state, version):
            # 학기 및 메시지 저장까지 모두 롤백된다.
            raise ConflictError("대화 상태가 변경되었습니다. 최신 카드를 확인해 주세요.")
        await drafts.sync(db, conv.id, state, msg, decision=(draft_id, "saved"))
        return msg


async def confirm_goal_draft(
    db: AsyncSession, user_id: str, conversation_id: int, draft_id: str, *, user_content: str,
) -> Message:
    """목표 전체·확정 메시지·저장 영수증을 한 트랜잭션으로 저장한다."""
    from app.schemas.goal_onboarding import GoalOnboardingDraft
    from app.services import goal_service, goal_onboarding_service
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        state = deepcopy(conv.agent_state)
        version = conv.state_version
        receipts = state.get("goal_confirmations", {})
        ledger = await drafts.require(db, conv, draft_id, "goal", allow_saved=True)
        if ledger.status == "saved":
            return await drafts.receipt(db, ledger)
        raw = ledger.payload
        if not isinstance(raw, dict) or raw.get("draft_id") != draft_id:
            raise ConflictError("현재 확정 가능한 목표 초안이 아닙니다. 최신 카드를 확인해 주세요.")
        try:
            draft = GoalOnboardingDraft.model_validate(raw)
        except ValidationError:
            raise ConflictError("목표 초안 정보가 올바르지 않습니다.") from None
        await goal_onboarding_service.validate_locked(db, user_id, draft, today_kst())
        goal_ids, task_ids = [], []
        for data in draft.goals:
            goal, tasks = await goal_service._insert_goal_locked(db, user_id, draft.snapshot.semester_id, data)
            goal_ids.append(goal.id)
            task_ids.extend(t.id for t in tasks)
        if task_ids:
            await user_repository.bump_plan_version(db, user_id)
        blocks = [UiBlock(type="goal_card", ref={"draft_id": draft_id, "status": "saved", "goal_ids": goal_ids})]
        blocks += [UiBlock(type="roadmap", ref={"goal_id": gid}) for gid in goal_ids]
        blocks += [UiBlock(type="task_card", ref={"task_id": tid}) for tid in task_ids]
        await _add_message(db, conv, MessageCreate(role="user", content=user_content))
        msg = await _add_message(db, conv, MessageCreate(role="assistant",
            content="목표와 계획을 저장했어요! 이번 주 작업부터 함께 시작해 볼까요?", ui_blocks=blocks))
        state["goal_draft"] = None
        state["goal_context"] = {}  # 다음 목표는 새 후보로 시작한다.
        state["onboarding_availability_week"] = None
        state["goal_semester_id"] = draft.snapshot.semester_id
        state["goal_confirmations"] = {**receipts, draft_id: msg.id}
        if not await conversation_repository.update_agent_state(db, user_id, conv.id, state, version):
            raise ConflictError("대화 상태가 변경되었습니다. 최신 카드를 확인해 주세요.")
        await drafts.sync(db, conv.id, state, msg, decision=(draft_id, "saved"))
        return msg


async def revise_goal_draft(
    db: AsyncSession, user_id: str, conversation_id: int, draft_id: str, *, user_content: str,
) -> Message:
    """이전 카드 확정을 무효화하고 목표 정보만 남겨 수정 대화로 돌아간다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        state = deepcopy(conv.agent_state)
        ledger = await drafts.require(db, conv, draft_id, "goal")
        raw = ledger.payload
        if not isinstance(raw, dict) or raw.get("draft_id") != draft_id:
            raise ConflictError("현재 수정 가능한 목표 초안이 아닙니다. 최신 카드를 확인해 주세요.")
        state["goal_draft"] = None
        ctx = state.get("goal_context", {})
        ctx["pending_plan"] = None
        ctx["draft_presented"] = False
        state["goal_context"] = ctx
        if not await conversation_repository.update_agent_state(db, user_id, conv.id, state, conv.state_version):
            raise ConflictError("대화 상태가 변경되었습니다. 다시 시도해 주세요.")
        await _add_message(db, conv, MessageCreate(role="user", content=user_content))
        msg = await _add_message(db, conv, MessageCreate(role="assistant",
            content="목표나 계획에서 수정하고 싶은 부분을 알려주세요. 기존 초안은 확정할 수 없어요."))
        await drafts.sync(db, conv.id, state, msg)
        return msg


async def _prepare_task_report_locked(db, user_id, conv, tasks, intent, today):
    """반드시 서버 후보에서 대상을 다시 확인하고 기존 B1 기록 서비스를 호출한다.
    반환 마지막 값은 명확하게 처리된 보고인지 여부(중복 보고 포함)다.
    """
    import re
    from app.agents.task_chat import normalized_target, matches_title, is_deictic_target, task_block, task_ref
    from app.repositories import progress_repository
    from app.services import progress_service, reward_service

    target = normalized_target(intent.target)
    if is_deictic_target(target):
        recent = await conversation_repository.list_messages(db, conv.id, limit=1)
        ref = (task_ref(recent[-1].ui_blocks) if recent and recent[-1].role == 'assistant'
               and not recent[-1].content.startswith('어떤 작업인지 정확히 확인') else None)
        matched = [t for t in tasks if t.id == ref]
    elif re.fullmatch(r'작업\s*#\s*[1-9][0-9]{0,17}', target):
        task_id = int(target.split('#')[-1].strip())
        matched = [t for t in tasks if t.id == task_id]
    else:
        matched = [t for t in tasks if matches_title(target, t.title)]
    if len(matched) != 1:
        candidates = (matched or [t for t in tasks if t.status in ('todo', 'partial', 'postponed')])[:10]
        content = "어떤 작업인지 정확히 확인하고 싶어요. 작업 제목 또는 '작업 #ID 완료했어'처럼 대상과 보고 내용을 함께 알려주세요. 아직 기록하지 않았어요."
        if candidates:
            content += '\n' + '\n'.join(f"- 작업 #{t.id}: {t.title}" for t in candidates)
        return content, [task_block(t.id) for t in candidates], False
    task = matched[0]
    blocks = [task_block(task.id)]
    if intent.kind == 'postpone_request':
        return f"'{task.title}' 작업을 미루려면 작업 배정 변경의 확인이 필요해요. 아직 변경하지 않았어요. 작업 카드의 미루기 기능을 이용해 주세요.", blocks, False
    if intent.kind == 'clarify_percent':
        return f"'{task.title}' 작업을 전체 기준으로 몇 퍼센트 진행했나요? 예: 작업 #{task.id} 70% 했어. 소요 시간이나 사유가 있다면 함께 알려주세요. 아직 기록하지 않았어요.", blocks, False
    performed_on = intent.performed_on or today
    metadata = any(x is not None for x in (intent.note, intent.reason, intent.actual_minutes))
    same_state = task.status == intent.kind and (intent.kind != 'partial' or task.progress_percent == intent.percent)
    conflict = f"'{task.title}'의 기존 기록과 충돌해요. 작업 카드에서 기존 실행 기록을 정정하거나 취소해 주세요. 아직 변경하지 않았어요."
    duplicate = f"'{task.title}' 작업은 이미 같은 상태로 기록되어 있어요. 중복 기록하지 않았어요."
    latest = await progress_repository.latest_event(db, task.id) if metadata or intent.performed_on is not None else None
    # 상태 변경 없는 보고와 부가 정보의 재전송은 최신 동일 기록과 비교한다.
    same_details = (latest is not None and latest.kind != 'undo' and latest.status == task.status
                    and latest.percent == task.progress_percent and latest.performed_on == performed_on
                    and latest.note == intent.note and latest.reason == intent.reason
                    and latest.actual_minutes == intent.actual_minutes)
    if same_state and not metadata:
        if intent.performed_on is not None and (latest is None or latest.performed_on != performed_on):
            return conflict, blocks, False
        return duplicate, blocks, True
    if intent.kind == 'observation' or same_state:
        # 완료 작업의 새 날짜를 완료로 오인하거나 미수행 보고로 완료를 취소하지 않는다.
        if task.status in ('skipped', 'postponed'):
            return conflict, blocks, False
        if task.status == 'done':
            if (latest is None or latest.performed_on != performed_on
                    or (intent.note is not None and not intent.note.startswith(('생각보다', '예상보다')))):
                return conflict, blocks, False
        if same_details:
            return duplicate, blocks, True
        # 이미 완료된 작업에 다른 시간/사유를 다시 보고하면 기존 기록 정정을 요청한다.
        # 별도의 정성 피드백(상태 변경 없음)은 같은 수행일에만 추가할 수 있다.
        if same_state and task.status == 'done':
            return conflict, blocks, False
        result = await progress_service.record_observation_locked(
            db, user_id, task.id, note=intent.note, reason=intent.reason,
            actual_minutes=intent.actual_minutes, performed_on=performed_on)
        content = f"'{task.title}' 작업의 수행 정보를 기록했어요. 기존 상태와 진행률은 유지했어요."
    elif task.status in ('done', 'skipped') or (intent.kind == 'partial' and task.progress_percent > intent.percent):
        return conflict, blocks, False
    else:
        result = await progress_service.record_locked(db, user_id, task.id, intent.progress().model_copy(update={'performed_on': performed_on}))
        status_text = {'done': '완료', 'partial': f'{result.task.progress_percent}% 진행', 'skipped': '건너뜀'}[result.task.status]
        content = f"'{result.task.title}' 작업을 {status_text}{'로' if result.task.status == 'done' else '으로'} 기록했어요."
        if result.task.status == 'done':
            notice = await reward_service.task_completion_notice_locked(db, user_id, task.id, result.event_id)
            if notice:
                content += ' ' + notice
    if intent.actual_minutes is not None:
        content += f' 실제 소요 시간은 {intent.actual_minutes}분으로 기록했어요.'
    if intent.reason is not None:
        content += ' 말해 준 사유도 저장했어요.'
    if intent.note is not None:
        content += ' 수행 메모도 저장했어요.'
    return content, [task_block(task.id, result.event_id)], True


async def task_chat_turn(db: AsyncSession, user_id: str, conversation_id: int | None, *,
                         user_content: str, intent, followup_enabled: bool = False,
                         today=None, availability_intent=None) -> Message:
    """작업 조회/보고와 메시지, 명시적 복합 발화의 가용 시간을 같은 트랜잭션으로 처리."""
    from app.agents.task_chat import TaskQuery, TaskReport, TaskClarification, task_block
    from app.repositories import task_repository
    from app.agents.chat_state import ChatAgentState
    from app.services.replan_chat_service import prepare_locked

    if not isinstance(intent, (TaskQuery, TaskReport, TaskClarification)):
        raise ValueError("지원하지 않는 작업 요청입니다.")
    today = today or today_kst()
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else Conversation(user_id=user_id)
        if conversation_id is None:
            await conversation_repository.add(db, conv)
        tasks = await task_repository.list_active_chat_tasks(db, user_id)
        blocks = []
        availability_recorded = False
        if isinstance(intent, TaskQuery):
            weekly = [t for t in tasks if t.week_start == intent.week_start]
            if intent.recommend:
                weekly = [t for t in weekly if t.status in ('todo', 'partial')]
            shown = weekly[:10]
            blocks = [task_block(t.id) for t in shown]
            content = f"{intent.week_start.isoformat()} 시작 주간의 {'남은 ' if intent.recommend else ''}작업이에요."
            if not shown:
                content = f"{intent.week_start.isoformat()} 시작 주간에 {'남은 ' if intent.recommend else ''}작업이 없어요."
            else:
                content += '\n' + '\n'.join(f"- {t.title} ({t.est_minutes}분, 진행률 {t.progress_percent}%)" for t in shown)
                if len(weekly) > len(shown):
                    content += f"\n전체 {len(weekly)}개 중 처음 {len(shown)}개예요."
                if intent.recommend:
                    content += f"\n먼저 '{shown[0].title}'부터 시작해 볼까요? 일별 배정은 아직 없어서 주간 작업을 기준으로 안내해요."
        elif isinstance(intent, TaskClarification):
            content = '실행 기록의 대상과 상태를 정확히 확인하고 싶어요. 아직 기록하지 않았어요.'
            if intent.suggestion:
                content += f' 다음 보고가 맞다면 그대로 보내 주세요: {intent.suggestion}'
            else:
                if re.fullmatch(r'못\s*했어(?:요)?[.!。 ]*',user_content.strip()):
                    content += ' 어떤 작업을 못 했나요? 작업 제목과 가능하면 이유도 알려주세요.'
                    choices=[t.title for t in tasks if t.status in ('todo','partial')][:5]
                    if choices:
                        content += ' 남은 작업 예: '+', '.join(choices)
                else:
                    content += " 작업 제목 또는 '작업 #ID 완료했어'처럼 한 가지씩 알려주세요."
        else:
            content, blocks, accepted = await _prepare_task_report_locked(db, user_id, conv, tasks, intent, today)
            if availability_intent is not None:
                if accepted:
                    # 실행 기록 이후의 최신 부하를 사용한다. 복합 경로는 검증된
                    # B1 결정론적 추천만 만들고 재배치를 자동 적용하지 않는다.
                    explanation, more_blocks, availability_recorded = await prepare_locked(
                        db, user_id, conv, availability_intent, today)
                    content += '\n\n' + explanation
                    blocks += more_blocks
                else:
                    content += ' 가용 시간도 아직 변경하지 않았어요. 실행 기록을 확인한 뒤 다시 알려주세요.'
        payload = deepcopy(conv.agent_state)
        if availability_recorded:
            state = ChatAgentState.from_storage(payload)
            payload = state.model_copy(update={'goal_draft': None, 'goal_context': state.goal_context.model_copy(update={'pending_plan': None})}).to_storage()
        if followup_enabled:
            content = await _append_followup_locked(db, user_id, conv.id, content, payload=payload)
        if conversation_id is not None:
            if not await conversation_repository.update_agent_state(db, user_id, conv.id, payload, conv.state_version):
                raise ConflictError("대화 상태가 변경되었습니다. 다시 시도해 주세요.")
        elif payload:
            conv.agent_state = payload
            conv.state_version = 1
        await _add_message(db, conv, MessageCreate(role='user', content=user_content))
        msg = await _add_message(db, conv, MessageCreate(role='assistant', content=content, ui_blocks=blocks))
        await drafts.sync(db, conv.id, payload, msg)
        return msg


async def accept_onboarding_availability(db, user_id, conversation_id, message, today):
    """Record an explicit answer to the immediately preceding onboarding week question.

    Availability is a fact independent of approval of a plan. A later generation
    failure does not roll back the explicit time. Never replace a concurrent
    confirmed value using an ambiguous bare duration.
    """
    from app.agents.chat_state import ChatAgentState
    from app.agents.onboarding_feedback import duration_answer, accepts_suggested_availability, goal_duration_text, missing_week, ready
    from app.agents.chat_availability import explicit_availability
    from app.services import goal_onboarding_service, planning_service
    explicit = explicit_availability(message, today)
    bare, issue = duration_answer(message)
    scoped = goal_duration_text(message)
    if scoped is not None:
        goal_minutes, goal_issue = duration_answer(scoped)
        if goal_minutes is not None or goal_issue is not None:
            issue = ('목표별 참고 시간과 전체 가용 시간은 달라요. 이 주에 모든 목표에 사용할 주간 전체 시간을 알려주세요. '
                     + (goal_issue or f'전체 시간도 {goal_minutes}분이라면 그렇게 다시 알려주세요.'))
    suggested = accepts_suggested_availability(message)
    if conversation_id is None or (explicit is None and bare is None and issue is None and not suggested):
        return None
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        state = ChatAgentState.from_storage(conv.agent_state)
        week = state.onboarding_availability_week
        if week is None or not ready(state.goal_context):
            return None
        recent = await conversation_repository.list_messages(db, conv.id, limit=1)
        if not recent or recent[-1].role != 'assistant' or not recent[-1].content.startswith(f'가용 시간 확인: {week.isoformat()} 시작 주.'):
            return None
        if explicit is not None and explicit[0] != week:
            return None
        snap = await goal_onboarding_service._snapshot_locked(db, user_id, today)
        if snap is None or snap.semester_id != state.goal_semester_id:
            return None
        row = next((w for w in snap.weeks if w.week_start == week), None)
        if row is None:
            return None
        if row.availability_confirmed is True:
            return conv.state_version, f'{week} 주의 이미 확정된 가용 시간 {row.available_minutes}분을 사용했어요. 변경하려면 날짜를 지정해 다시 입력해 주세요.'
        if missing_week(snap) != row:
            return None
        if issue is not None:
            return conv.state_version, issue
        if suggested and (row.available_minutes is None or not 0 <= row.available_minutes <= 10080):
            return conv.state_version, '아직 이 주에 사용할 수 있는 제안 시간이 없어요. 주간 시간을 직접 알려주세요.'
        minutes = explicit[1] if explicit is not None else row.available_minutes if suggested else bare
        await planning_service.set_availability_locked(db, user_id, week, minutes, 'chat')
        return conv.state_version, f'{week} 주의 가용 시간 {minutes}분을 확정했어요.'


async def semester_report_chat_turn(db, user_id, conversation_id, *, user_content, target):
    """Read-only semester aggregates; no new weekly report, reward or semester mutation."""
    from app.services import review_service
    from app.agents.reflector import render_semester_report
    async with db.begin():
        if conversation_id is not None:
            await _owned(db, user_id, conversation_id)
        semesters = await semester_repository.list_semesters(db, user_id)
        if target.startswith('#') and target[1:].isdigit():
            matches = [s for s in semesters if str(s.id)==target[1:]]
        elif target in ('이번 학기','현재 학기','학기'):
            current = await semester_repository.find_current(db, user_id, today_kst())
            matches = [current] if current else []
        else:
            matches = [s for s in semesters if s.name == target]
        sid = matches[0].id if len(matches)==1 else None
        names = [f'{s.name} (#{s.id})' for s in (matches or semesters)[:10]]
    if sid is None:
        text = '회고할 학기를 정확히 알려주세요. ' + ('학기 이름 또는 학기 #ID 회고하기: '+', '.join(names) if names else '저장된 학기가 없어요.')
    else:
        report = await review_service.get_semester_review(db, user_id, sid)
        text = render_semester_report(report)
    return await save_chat_turn(db,user_id,conversation_id,user_content=user_content,assistant_content=text)


async def review_chat_turn(db: AsyncSession, user_id: str, conversation_id: int | None, *,
                           user_content: str, intent, today, settings) -> Message:
    from datetime import date
    from app.agents.reflector import followup_text
    from app.services import reflector_service, review_service
    from app.repositories import review_repository

    async def conversation_context():
        if conversation_id is None:
            return None, None, None
        conv = await _owned(db, user_id, conversation_id)
        recent = await conversation_repository.list_messages(db, conv.id, limit=1)
        return conv, conv.state_version, recent[-1] if recent else None

    async with db.begin():
        await user_repository.lock_user(db, user_id)
        _, expected_version, recent = await conversation_context()
        expected_message = recent.id if recent else None
        week = intent.week
        if intent.action == 'followup' and week is None and recent is not None and recent.role == 'assistant':
            cards = [b for b in recent.ui_blocks if b.get('type') == 'review_panel']
            if len(cards) == 1:
                try:
                    week = date.fromisoformat(cards[0]['ref']['week_start'])
                except (KeyError, ValueError, TypeError):
                    week = None
        snap = (await reflector_service.snapshot_locked(db, user_id, week, today)
                if intent.action == 'generate' else None)
    narrative = await reflector_service.generate(snap, settings) if snap else None
    db.expire_all()
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv, version, recent = await conversation_context()
        if version != expected_version or (recent.id if recent else None) != expected_message:
            raise ConflictError('회고 생성 중 대화가 변경됐어요. 다시 요청해 주세요.')
        blocks = []
        if snap:
            review, _ = await reflector_service.finish_locked(db, user_id, snap, narrative, today)
            content = review.narrative or review_service.NO_RECORDS
            content += '\n\n저장된 회고는 생성 시점 기준이에요. 회고 근거 알려줘 또는 회고 기준 다음 주 뭐부터 할까라고 이어서 물어보세요.'
            blocks = [UiBlock(type='review_panel', ref={'week_start': snap.week.isoformat()})]
        elif intent.action == 'followup' and week is not None:
            reflector_service.validate_week(week, today)
            row = await review_repository.get_by_week(db, user_id, week)
            if row is None or row.narrative is None:
                content = '해당 주에 저장된 회고 서술이 없어요. 먼저 회고하기를 요청해 주세요.'
            else:
                content = followup_text(row.narrative, intent.section)
                if intent.section == 'basis':
                    refs = ', '.join(f"작업 #{r['task_id']}/기록 #{r['event_id']}" for r in row.references[:30])
                    content += '\n\n집계 기준 참조: ' + (refs or '없음')
                    if len(row.references) > 30:
                        content += ' (나머지는 저장된 회고의 references에서 확인할 수 있어요.)'
                    content += '\n집계 참조와 대표 서술 근거는 다를 수 있어요.'
                blocks = [UiBlock(type='review_panel', ref={'week_start': week.isoformat()})]
        else:
            content = ('회고할 주를 알려주세요. 이번 주 회고하기, 지난주 회고하기 또는 '
                       '2026-12-14 주 회고하기처럼 연도를 포함한 월요일 날짜를 사용할 수 있어요. 미래 주의 회고는 만들지 않아요.')
        if conv is None:
            conv = Conversation(user_id=user_id)
            await conversation_repository.add(db, conv)
            conv.state_version = 1
        elif not await conversation_repository.update_agent_state(db, user_id, conv.id, deepcopy(conv.agent_state), conv.state_version):
            raise ConflictError('대화 상태가 변경되었습니다. 다시 시도해 주세요.')
        await _add_message(db, conv, MessageCreate(role='user', content=user_content))
        return await _add_message(db, conv, MessageCreate(role='assistant', content=content, ui_blocks=blocks))


async def memory_chat_turn(db: AsyncSession, user_id: str, conversation_id: int | None, *,
                           user_content: str, intent) -> Message:
    """사용자 명시 요청에 한해 기억과 대화 기록을 원자적으로 처리한다."""
    from app.agents.learner import parse_preference, parse_memory_turn
    from app.schemas.memory import MemoryCreate, MemoryUpdate
    from app.services import memory_service

    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else Conversation(user_id=user_id)
        if conversation_id is None:
            await conversation_repository.add(db, conv)
        recent = await conversation_repository.list_messages(db, conv.id, limit=2) if intent.action == 'forget' else []
        user_msg = await _add_message(db, conv, MessageCreate(role='user', content=user_content))
        memories = await memory_service.list_memories_locked(db, user_id)
        by_id = {m.id: m for m in memories}
        action, pref = intent.action, intent.preference
        if action == 'suggest':
            content = (f'다음 계획에 ‘{pref.content}’라는 선호를 참고할까요? 아직 저장하지 않았어요. '
                       f'저장하려면 다음과 같이 알려주세요: 기억해: {pref.content}')
        elif action == 'save':
            same_scope = []
            for m in memories:
                old = parse_preference(m.content)
                if m.kind == 'stated' and old and (old.kind, old.topic) == (pref.kind, pref.topic):
                    same_scope.append((m, old))
            if same_scope:
                m, old = same_scope[-1]
                if old == pref and m.status == 'active' and m.scope == pref.scope:
                    content = f'기억 #{m.id}에 이미 저장된 선호예요. 중복 저장하지 않았어요.'
                else:
                    content = (f'같은 범위의 기억 #{m.id}이 이미 있어요. 자동으로 덮어쓰거나 켜지 않았어요. '
                               f'수정하려면 기억 #{m.id} 수정: {pref.content} 라고 알려주세요. '
                               '꺼 둔 기억은 다시 켜야 추천에 사용해요.')
            else:
                m = await memory_service.create_memory_locked(db, user_id, MemoryCreate(kind='stated',
                    content=pref.content, scope=pref.scope, source='user_message',
                    evidence=[{'message_id': user_msg.id}], sample_size=1))
                content = (f'기억 #{m.id}에 선호를 저장했어요: {pref.content}. 앞으로 계획과 재계획 추천에 참고해요. '
                           f'취소하려면 기억 #{m.id} 삭제라고 알려주거나 기억 패널에서 삭제할 수 있어요.')
        elif action == 'patterns':
            content = await memory_service.describe_patterns_locked(db, user_id, today_kst())
        elif action == 'suggest_small':
            content = '긴 작업을 작은 단위로 나눠 볼까요? 예를 들어 코딩은 30분씩 나눠서 추천해줘라고 알려주세요. 아직 기억이나 계획을 변경하지 않았어요.'
        elif action == 'list':
            content = '저장된 선호와 추론된 기억을 기억 패널에서 확인할 수 있어요.' if memories else '아직 저장된 기억이 없어요.'
            for m in memories[:30]:
                status = '꺼짐' if m.status == 'off' else '확인 필요' if m.kind == 'inferred' and not m.last_confirmed_at else '켜짐'
                content += f'\n- 기억 #{m.id} ({"직접 진술" if m.kind == "stated" else "추론"}, {status}): {m.content[:300]}'
            if len(memories) > 30:
                content += '\n나머지 기억은 패널에서 확인해 주세요.'
        elif action == 'forget':
            # 직전 사용자 발화로 실제 생성한 기억만 확실한 지시 대상으로 본다.
            matches = []
            if (len(recent) == 2 and recent[0].role == 'user' and recent[1].role == 'assistant'
                    and any(b.get('type') == 'memory_panel' for b in recent[1].ui_blocks)):
                prior = parse_memory_turn(recent[0].content)
                if prior and prior.action == 'save':
                    matches = [m for m in memories if m.kind == 'stated' and m.content == prior.preference.content
                        and m.scope == prior.preference.scope and any(e.get('message_id') == recent[0].id for e in m.evidence)]
            if len(matches) == 1:
                mid = matches[0].id
                await memory_service.delete_memory_locked(db, user_id, mid)
                content = f'방금 저장한 기억 #{mid}과 연결된 근거 참조를 삭제했어요. 원본 대화는 남아요.'
            else:
                content = ('이 발화로 새 기억을 저장하지 않았어요. 이미 저장한 기억을 지우려면 기억 패널에서 선택하거나 '
                           '기억 #ID 삭제라고 알려주세요. 원본 대화는 별도로 관리돼요.')
        elif action == 'clarify':
            content = ('아직 기억을 변경하지 않았어요. 지원하는 예: 코딩은 30분씩 나눠서 추천해줘 / '
                       '기억 #ID 수정: 코딩은 45분씩 나눠서 추천해줘 / 기억 #ID 삭제. '
                       '기억 패널에서도 수정·끄기·삭제할 수 있어요.')
        else:
            m = by_id.get(intent.memory_id)
            if m is None:
                raise NotFoundError(memory_service.MEMORY_NOT_FOUND)
            if action == 'update':
                await memory_service.update_memory_locked(db, user_id, m.id, MemoryUpdate(content=pref.content, scope=pref.scope))
                content = f'기억 #{m.id}을 수정했어요. 꺼 둔 기억은 계속 꺼져 있고, 수정된 추론 기억은 다시 확인해야 해요.'
            elif action in ('off', 'on'):
                await memory_service.update_memory_locked(db, user_id, m.id, MemoryUpdate(status='off' if action == 'off' else 'active'))
                content = f'기억 #{m.id}을 {"껐어요. 추천에서 제외해요." if action == "off" else "켰어요. 추론 기억은 확인된 경우에만 추천에 사용해요."}'
            elif action == 'confirm':
                await memory_service.confirm_memory_locked(db, user_id, m.id)
                content = f'기억 #{m.id}을 확인했어요. 켜진 기억 중 지원하는 계획 선호를 추천에 참고해요.'
            elif action == 'delete':
                mid = m.id
                await memory_service.delete_memory_locked(db, user_id, mid)
                content = f'기억 #{mid}과 연결된 근거 참조를 삭제했어요. 추천에 사용하지 않아요. 원본 대화는 남아요.'
            else:
                raise ValueError('지원하지 않는 기억 요청입니다.')
        # 대화 버전은 기존 수집 맥락을 유지하면서 갱신한다. 계획 버전 변경은
        # 다른 대화의 초안/조정안도 기존 승인 검증에서 차단한다.
        payload = deepcopy(conv.agent_state)
        if conversation_id is not None:
            if not await conversation_repository.update_agent_state(db, user_id, conv.id, payload, conv.state_version):
                raise ConflictError('대화 상태가 변경되었습니다. 다시 시도해 주세요.')
        else:
            conv.state_version = 1
        return await _add_message(db, conv, MessageCreate(role='assistant', content=content,
            ui_blocks=[UiBlock(type='memory_panel', ref={})]))


async def replan_decision_turn(db: AsyncSession, user_id: str, conversation_id: int, *,
                               user_content: str, decision: str) -> Message | None:
    from app.services import proposal_service
    from app.agents.chat_state import ChatAgentState

    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        recent = await conversation_repository.list_messages(db, conv.id, limit=1)
        if not recent or recent[-1].role != 'assistant':
            return None
        blocks = recent[-1].ui_blocks
        # 일반 동의 표현은 카드 외 별도 질문이나 복합 응답이 없는 경우만 처리한다.
        if not user_content.strip().startswith('조정안') and (len(blocks) != 1 or '\n\n' in recent[-1].content):
            return None
        cards = [b for b in blocks if b.get('type') == 'replan_card']
        if len(cards) != 1 or any(b.get('type') not in ('task_card', 'replan_card') for b in blocks):
            return None
        pid = cards[0].get('ref', {}).get('proposal_id')
        if not isinstance(pid, int) or pid != conv.pending_proposal_id:
            return None
        current = await proposal_repository.get(db, user_id, pid)
        if current is None:
            raise NotFoundError(PROPOSAL_NOT_FOUND)
        # 승인/거절 재전송 시 새로운 변경이나 초안 무효화가 발생하지 않도록 한다.
        already_decided = current.status != 'pending'
        handler = {'approve': proposal_service.approve_locked, 'reject': proposal_service.reject_locked}[decision]
        # ConflictError propagates as 409; no partial writes or misleading success message.
        result = await handler(db, user_id, pid)
        payload = deepcopy(conv.agent_state)
        if decision == 'approve' and not already_decided:
            state = ChatAgentState.from_storage(payload)
            payload = state.model_copy(update={'goal_draft': None, 'goal_context': state.goal_context.model_copy(update={'pending_plan': None})}).to_storage()
        if not await conversation_repository.update_agent_state(db, user_id, conv.id, payload, conv.state_version):
            raise ConflictError('대화 상태가 변경되었습니다. 다시 시도해 주세요.')
        content = ('조정안을 승인하여 작업 변경을 반영했어요. 변경 이력에 저장했어요.' if result.status == 'approved'
                   else '조정안을 거절했어요. 작업 배정과 이미 기록한 가용 시간·실적은 그대로 유지해요.')
        if already_decided:
            content = '이미 승인된 조정안이에요. 중복 적용하지 않았어요.' if decision == 'approve' else '이미 거절된 조정안이에요. 추가 변경하지 않았어요.'
        await _add_message(db, conv, MessageCreate(role='user', content=user_content))
        msg = await _add_message(db, conv, MessageCreate(role='assistant', content=content,
            ui_blocks=[UiBlock(type='replan_card', ref={'proposal_id': pid})]))
        await drafts.sync(db, conv.id, payload, msg)
        return msg


async def replan_chat_turn(db: AsyncSession, user_id: str, conversation_id: int | None, *,
                           user_content: str, intent, today, use_adjuster=False, recommendation=None,
                           followup_enabled: bool = False) -> Message:
    """조정안/메시지와 명시적 가용 시간 기록을 원자적으로 저장한다. 승인 자체는 기존 B1 API만 담당."""
    from app.agents.chat_state import ChatAgentState
    from app.services.replan_chat_service import prepare_locked

    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else Conversation(user_id=user_id)
        if conversation_id is None:
            await conversation_repository.add(db, conv)
        content, blocks, recorded = await prepare_locked(db, user_id, conv, intent, today, use_adjuster=use_adjuster, recommendation=recommendation)
        payload = deepcopy(conv.agent_state)
        if recorded:
            state = ChatAgentState.from_storage(payload)
            payload = state.model_copy(update={'goal_draft': None, 'goal_context': state.goal_context.model_copy(update={'pending_plan': None})}).to_storage()
            if state.goal_context.state.candidates:
                content += ' 수집한 목표 정보는 유지했어요. 필수 정보를 이어서 답하거나 계획 다시 생성이라고 말해 주세요.'
        if followup_enabled:
            content = await _append_followup_locked(db, user_id, conv.id, content, payload=payload)
        if conversation_id is None:
            conv.agent_state = payload
            conv.state_version = 1
        elif not await conversation_repository.update_agent_state(db, user_id, conv.id, payload, conv.state_version):
            raise ConflictError('대화 상태가 변경되었습니다. 다시 시도해 주세요.')
        await _add_message(db, conv, MessageCreate(role='user', content=user_content))
        msg = await _add_message(db, conv, MessageCreate(role='assistant', content=content, ui_blocks=blocks))
        await drafts.sync(db, conv.id, payload, msg)
        return msg


async def _save_followup_turn_locked(db, user_id, conv, state, user_content, content, blocks=None, *, decision=None):
    """Shared atomic chat write for goal completion and semester review."""
    from app.agents.chat_state import ChatAgentState
    state = drafts.normalize(ChatAgentState.from_storage(state).to_storage(), blocks or [])
    if not await conversation_repository.update_agent_state(db, user_id, conv.id, state, conv.state_version):
        raise ConflictError('대화 상태가 변경되었습니다. 다시 시도해 주세요.')
    await _add_message(db, conv, MessageCreate(role='user', content=user_content))
    msg = await _add_message(db, conv, MessageCreate(role='assistant', content=content, ui_blocks=blocks or []))
    await drafts.sync(db, conv.id, state, msg, decision=decision)
    return msg


async def goal_completion_turn(db: AsyncSession, user_id: str, conversation_id: int | None, *,
                               user_content: str, target: str) -> Message:
    from app.repositories import goal_repository
    from app.services import goal_service
    import re
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else Conversation(user_id=user_id)
        if conversation_id is None:
            await conversation_repository.add(db, conv)
        current = await semester_repository.find_current(db, user_id, today_kst())
        goals = [g for g in await goal_repository.list_goals(db, user_id)
                 if current is not None and g.semester_id == current.id and g.status in ('active', 'done')]
        id_match = re.fullmatch(r'#\s*([1-9][0-9]{0,17})', target)
        matched = [g for g in goals if (g.id == int(id_match[1]) if id_match else
                   ' '.join(g.title.split()) == target)]
        state = deepcopy(conv.agent_state)
        if len(matched) != 1:
            content = '달성한 목표를 정확히 확인하지 못했어요. 현재 학기의 목표 제목이나 목표 #ID를 알려주세요. 아직 기록하지 않았어요.'
            choices = (matched or [g for g in goals if g.status == 'active'])[:10]
            if choices:
                content += '\n' + '\n'.join(f'- 목표 #{g.id}: {g.title}' for g in choices)
        else:
            goal = matched[0]
            if goal.status == 'done':
                content = f"'{goal.title}'은 이미 달성한 목표예요. 중복 기록하지 않았어요."
            else:
                acorns = await goal_service._complete_goal_locked(db, user_id, goal)
                content = f"'{goal.title}'의 달성을 기록했어요."
                if acorns:
                    content += f' 이번 달성으로 도토리 {acorns}개를 받았어요.'
                # 목표 상태, 보상, 후속 질문 및 대화가 한 트랜잭션에 속한다.
                content = await _append_followup_locked(db, user_id, conv.id, content, payload=state)
        return await _save_followup_turn_locked(db, user_id, conv, state, user_content, content)


def _semester_values(semester):
    return {'name': semester.name, 'start_date': semester.start_date.isoformat(), 'end_date': semester.end_date.isoformat()}


def _semester_review_block(review):
    return UiBlock(type='semester_card', ref={'draft_id': review['draft_id'], 'status': 'pending',
        'mode': 'reuse' if review['base'] == review['proposed'] else 'update',
        'semester_id': review['semester_id'], **review['proposed']})


async def semester_review_turn(db: AsyncSession, user_id: str, conversation_id: int | None, *, user_content: str) -> Message:
    from uuid import uuid4
    from app.agents.semester_setting import FIRST_QUESTION
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id) if conversation_id is not None else Conversation(user_id=user_id)
        if conversation_id is None:
            await conversation_repository.add(db, conv)
        state = deepcopy(conv.agent_state)
        state.setdefault('schema_version', 1)
        current = await semester_repository.find_current(db, user_id, today_kst())
        if current is None:
            state['semester_review'] = None
            if state.get('semester_collection') is None:
                state['semester_collection'] = {}
            return await _save_followup_turn_locked(db, user_id, conv, state, user_content, FIRST_QUESTION)
        base = _semester_values(current)
        review = state.get('semester_review')
        if not review or review['semester_id'] != current.id or review['base'] != base:
            review = {'draft_id': f's-{uuid4()}', 'semester_id': current.id, 'base': base, 'proposed': base.copy()}
        state.update(semester_collection=None, semester_review=review)
        return await _save_followup_turn_locked(db, user_id, conv, state, user_content,
            '등록된 학기 정보예요. 달라진 항목만 카드에서 수정하거나 그대로 확정해 주세요.', [_semester_review_block(review)])


async def revise_semester_draft(db: AsyncSession, user_id: str, conversation_id: int, draft_id: str, *,
                                user_content: str, changes) -> Message:
    from uuid import uuid4
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        state = deepcopy(conv.agent_state)
        ledger = await drafts.require(db, conv, draft_id, 'semester')
        is_review = ledger.semester_id is not None
        review = ledger.payload if is_review else None
        collection = ledger.payload if not is_review else None
        if is_review:
            current = await semester_repository.find_current(db, user_id, today_kst())
            if current is None or current.id != review['semester_id'] or _semester_values(current) != review['base']:
                raise ConflictError('학기 정보가 변경되었습니다. 다시 확인해 주세요.')
            original = review['proposed']
        elif collection and collection.get('draft_id') == draft_id:
            original = {k: collection.get(k) for k in ('name', 'start_date', 'end_date')}
        else:
            raise ConflictError('현재 수정 가능한 학기 초안이 아닙니다.')
        try:
            validated = SemesterCreate.model_validate({**original, **changes.model_dump(exclude_unset=True)})
        except ValidationError:
            raise ConflictError('학기 정보 또는 기간이 올바르지 않습니다.') from None
        if validated.end_date < today_kst():
            raise ConflictError('이미 종료된 기간으로 변경할 수 없습니다.')
        values = validated.model_dump(mode='json')
        if is_review:
            review = {**review, 'draft_id': f's-{uuid4()}', 'proposed': values}
            state['semester_review'] = review
            block = _semester_review_block(review)
        else:
            new_id = f's-{uuid4()}'
            state['semester_collection'] = {**values, 'draft_id': new_id}
            state['semester_review'] = None
            block = UiBlock(type='semester_card', ref={'draft_id': new_id, 'status': 'pending',
                'mode': 'create', 'semester_id': None, **values})
        return await _save_followup_turn_locked(db, user_id, conv, state, user_content,
            '수정한 학기 초안이에요. 아직 저장하지 않았어요. 확인 후 확정해 주세요.', [block])


async def get_onboarding_draft_status(db: AsyncSession, user_id: str, conversation_id: int, draft_id: str):
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        status, _ = await drafts.status(db, conv, draft_id)
        return status


async def reject_onboarding_draft(db: AsyncSession, user_id: str, conversation_id: int, draft_id: str, *, user_content: str) -> Message:
    """초안만 취소한다. 업무 데이터와 이미 기록된 가용 시간은 유지한다."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        conv = await _owned(db, user_id, conversation_id)
        status, row = await drafts.status(db, conv, draft_id)
        if status.status == "rejected":
            return await drafts.receipt(db, row)
        if status.status != "pending":
            raise ConflictError("현재 취소 가능한 초안이 아닙니다.")
        await drafts.require(db, conv, draft_id, status.kind)
        state = deepcopy(conv.agent_state)
        if status.kind == "goal":
            state.update(goal_draft=None, goal_context={})
            content = "목표 초안을 취소했어요. 이미 저장된 목표와 가용 시간은 변경하지 않았어요."
        else:
            # 같은 종류의 다른 초안이 있더라도 선택한 초안만 닫는다.
            for key in ("semester_collection", "semester_review"):
                if (state.get(key) or {}).get("draft_id") == draft_id:
                    state[key] = None
            content = "학기 초안을 취소했어요. 이미 저장된 학기 정보는 변경하지 않았어요."
        block = UiBlock(type=f"{status.kind}_card", ref={"draft_id": draft_id, "status": "rejected"})
        return await _save_followup_turn_locked(db, user_id, conv, state, user_content, content, [block], decision=(draft_id, "rejected"))
