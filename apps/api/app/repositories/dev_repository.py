"""개발 전용: 한 사용자의 업무 데이터를 모두 지운다 (/dev/seed 초기화용)."""

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AvailabilityChange, AvailabilityPattern, ChangeLog, ChangeProposal, Conversation, Goal, Memory, Message, Milestone,
    ProgressEvent, RewardTarget, RewardTransaction, Semester, Task, User, WeeklyAvailability, WeeklyReview,
)


async def reset_user_data(db: AsyncSession, user_id: str) -> None:
    goal_ids = select(Goal.id).where(Goal.user_id == user_id)
    task_ids = select(Task.id).where(Task.goal_id.in_(goal_ids))
    proposal_ids = select(ChangeProposal.id).where(ChangeProposal.user_id == user_id)
    conversation_ids = select(Conversation.id).where(Conversation.user_id == user_id)

    reward_target_ids = select(RewardTarget.id).where(RewardTarget.user_id == user_id)
    await db.execute(delete(RewardTransaction).where(RewardTransaction.reward_target_id.in_(reward_target_ids)))
    await db.execute(delete(RewardTarget).where(RewardTarget.user_id == user_id))
    await db.execute(delete(WeeklyReview).where(WeeklyReview.user_id == user_id))
    await db.execute(delete(Message).where(Message.conversation_id.in_(conversation_ids)))
    await db.execute(delete(Conversation).where(Conversation.user_id == user_id))
    await db.execute(delete(ChangeLog).where(ChangeLog.proposal_id.in_(proposal_ids)))
    await db.execute(delete(ChangeProposal).where(ChangeProposal.user_id == user_id))
    # 정정·취소 이벤트가 원본을 참조하므로 참조를 먼저 끊는다
    await db.execute(update(ProgressEvent).where(ProgressEvent.task_id.in_(task_ids)).values(corrects_event_id=None))
    await db.execute(delete(ProgressEvent).where(ProgressEvent.task_id.in_(task_ids)))
    await db.execute(delete(Task).where(Task.goal_id.in_(goal_ids)))
    await db.execute(delete(Milestone).where(Milestone.goal_id.in_(goal_ids)))
    await db.execute(delete(Goal).where(Goal.user_id == user_id))
    await db.execute(delete(Semester).where(Semester.user_id == user_id))
    await db.execute(update(AvailabilityChange).where(AvailabilityChange.user_id == user_id).values(undone_by_id=None))
    await db.execute(delete(AvailabilityChange).where(AvailabilityChange.user_id == user_id))
    await db.execute(delete(WeeklyAvailability).where(WeeklyAvailability.user_id == user_id))
    await db.execute(delete(AvailabilityPattern).where(AvailabilityPattern.user_id == user_id))
    await db.execute(delete(Memory).where(Memory.user_id == user_id))
    await db.execute(update(User).where(User.id == user_id).values(plan_version=0, reward_task_minutes=0, acorn_balance=0))
