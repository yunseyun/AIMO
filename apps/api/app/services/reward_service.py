"""도토리 지급·회수 (S-03 11번, data-model 8번). 보상은 코드가 지급하고 LLM은 지급하지 않는다.

- 작업: 보상 자격이 있는 완료 작업의 고정 예상 분(reward_minutes)을 누적하고, `floor(누적 분 / 30)`의 변화량만 지급·회수한다.
- 마일스톤 10개 · 목표 30개 · 주간 회고 3개: 대상별 1회.
- 먹이주기: 사용자가 다람쥐에게 도토리 1개를 쓴다. 잔액이 1보다 작으면 거절한다.
  먹이를 준 뒤 완료 취소로 회수하면 잔액이 음수가 될 수 있다(0에서 멈추면 완료·먹이·취소 반복으로 도토리를 다시 얻을 수 있어서. 2026-12-17 결정).
- 거래는 (대상, 원인) 유니크라 같은 이벤트를 다시 처리해도 중복 지급하지 않는다.

지급 함수는 호출한 서비스의 트랜잭션 안에서 실행한다(상태 변경·누적 분·거래·잔액을 함께 커밋). 호출 전에 사용자 행을 잠근다.
"""

from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConflictError

from app.models import RewardTransaction, Task, User
from app.repositories import reward_repository, user_repository
from app.schemas.reward import FeedOut, RewardHistoryItem, RewardsOut

MINUTES_PER_ACORN = 30
ACHIEVEMENT_ACORNS = {"milestone": 10, "goal": 30, "weekly_review": 3}
ACHIEVED = "achieved"
FEED_TARGET_ID = 0
NO_ACORNS = "줄 수 있는 도토리가 없어요."


async def _user(db: AsyncSession, user_id: str) -> User:
    return await user_repository.get_user(db, user_id)


async def on_task_status_change(db: AsyncSession, user_id: str, task: Task, was_done: bool, event_id: int) -> None:
    """실행 기록·정정·취소로 작업의 완료 여부가 바뀌면 누적 분을 고치고 도토리 변화량을 지급·회수한다.
    부분 완료는 보상하지 않는다."""
    is_done = task.status == "done"
    if was_done == is_done:
        return
    target = await reward_repository.get_or_create_target(db, user_id, "task", task.id)
    cause = f"progress_event:{event_id}"
    if await reward_repository.has_transaction(db, target.id, cause):
        return
    user = await _user(db, user_id)
    minutes_delta = task.reward_minutes if is_done else -task.reward_minutes
    before = user.reward_task_minutes
    user.reward_task_minutes = max(0, before + minutes_delta)
    acorn_delta = user.reward_task_minutes // MINUTES_PER_ACORN - before // MINUTES_PER_ACORN
    user.acorn_balance += acorn_delta
    await reward_repository.add_transaction(db, RewardTransaction(
        reward_target_id=target.id, cause=cause, minutes_delta=minutes_delta, acorn_delta=acorn_delta,
    ))


async def grant_achievement(db: AsyncSession, user_id: str, reward_type: str, target_id: int) -> int:
    """마일스톤·목표 달성 확인, 주간 회고에 대상별 1회 지급한다. 이미 지급했으면 0을 돌려준다."""
    target = await reward_repository.get_or_create_target(db, user_id, reward_type, target_id)
    if await reward_repository.has_transaction(db, target.id, ACHIEVED):
        return 0
    acorns = ACHIEVEMENT_ACORNS[reward_type]
    user = await _user(db, user_id)
    user.acorn_balance += acorns
    await reward_repository.add_transaction(db, RewardTransaction(
        reward_target_id=target.id, cause=ACHIEVED, minutes_delta=0, acorn_delta=acorns,
    ))
    return acorns


def cause_event_id(reward_type: str, cause: str) -> int | None:
    """기존 원장의 cause 문자열에서 작업 실행 이벤트 ID를 노출한다."""
    prefix = "progress_event:"
    if reward_type != "task" or not cause.startswith(prefix):
        return None
    value = cause[len(prefix):]
    if not value or not value.isascii() or not value.isdigit():
        return None
    return int(value) or None


async def task_completion_notice_locked(
    db: AsyncSession, user_id: str, task_id: int, event_id: int,
) -> str:
    """호출자의 트랜잭션에서 실제 완료 거래만 읽어 안내한다. 새 보상은 지급하지 않는다."""
    tx = await reward_repository.find_task_transaction(db, user_id, task_id, event_id)
    if tx is None or tx.minutes_delta <= 0:
        return ""
    if tx.acorn_delta > 0:
        return f"이번 완료로 도토리 {tx.acorn_delta}개를 받았어요."
    if tx.acorn_delta == 0:
        return f"이번 완료로 보상 시간 {tx.minutes_delta}분이 누적됐어요. 새로 지급된 도토리는 없어요."
    return ""


async def get_rewards(db: AsyncSession, user_id: str) -> RewardsOut:
    async with db.begin():
        user = await _user(db, user_id)
        history = await reward_repository.list_history(db, user_id)
        return RewardsOut(
            acorns=user.acorn_balance,
            task_minutes=user.reward_task_minutes,
            carry_minutes=user.reward_task_minutes % MINUTES_PER_ACORN,
            history=[
                RewardHistoryItem(
                    id=tx.id, reward_type=t.reward_type, target_id=t.target_id,
                    cause_event_id=cause_event_id(t.reward_type, tx.cause),
                    minutes_delta=tx.minutes_delta, acorn_delta=tx.acorn_delta, created_at=tx.created_at,
                )
                for tx, t in history
            ],
        )


async def feed(db: AsyncSession, user_id: str) -> FeedOut:
    """다람쥐에게 도토리 1개를 준다 (프론트 버튼 전용, B2 호출 금지). 잔액이 1보다 작으면 409."""
    async with db.begin():
        await user_repository.lock_user(db, user_id)
        user = await _user(db, user_id)
        if user.acorn_balance < 1:
            raise ConflictError(NO_ACORNS)
        target = await reward_repository.get_or_create_target(db, user_id, "feed", FEED_TARGET_ID)
        user.acorn_balance -= 1
        await reward_repository.add_transaction(db, RewardTransaction(
            reward_target_id=target.id, cause=f"feed:{uuid4().hex}", minutes_delta=0, acorn_delta=-1,
        ))
        return FeedOut(acorns=user.acorn_balance)
