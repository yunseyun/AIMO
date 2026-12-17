"""후속 질문 조회/저장. 호출자가 사용자 잠금 및 트랜잭션을 소유한다."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Goal, OnboardingFollowup, Semester


async def pending(db: AsyncSession, user_id: str, today: date):
    seen = set((await db.execute(select(OnboardingFollowup.kind, OnboardingFollowup.target_id)
                                .where(OnboardingFollowup.user_id == user_id))).all())
    ended = (await db.execute(select(Semester).where(
        Semester.user_id == user_id, Semester.end_date < today,
    ).order_by(Semester.end_date.desc(), Semester.id.desc()))).scalars().all()
    completed = (await db.execute(select(Goal).where(
        Goal.user_id == user_id, Goal.status == 'done', Goal.completed_at.is_not(None),
    ).order_by(Goal.completed_at.desc(), Goal.id.desc()))).scalars().all()
    return ([s for s in ended if ('semester_ended', s.id) not in seen],
            [g for g in completed if ('goal_completed', g.id) not in seen])


async def record(db: AsyncSession, user_id: str, conversation_id: int, events: list[tuple[str, int]]) -> None:
    db.add_all([OnboardingFollowup(user_id=user_id, conversation_id=conversation_id,
                                  kind=kind, target_id=target_id) for kind, target_id in events])
    await db.flush()
