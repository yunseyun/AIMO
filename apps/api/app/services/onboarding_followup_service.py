"""DB 사실에 근거한 후속 질문. 메시지 저장과 동일한 트랜잭션에서만 호출한다."""
from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.semester_setting import FIRST_QUESTION
from app.repositories import onboarding_followup_repository, semester_repository


async def prepare_locked(db: AsyncSession, user_id: str, today: date, *, collecting_answer: bool = False):
    current = await semester_repository.find_current(db, user_id, today)
    ended, completed = await onboarding_followup_repository.pending(db, user_id, today)
    events = [('semester_ended', s.id) for s in ended] + [('goal_completed', g.id) for g in completed]
    if not events:
        return current, [], None
    parts = []
    if ended:
        parts.append(f"'{ended[0].name}' 학기가 종료되었어요. 이전 학기와 목표 기록은 그대로 남아 있어요.")
    if completed:
        parts.append(f"'{completed[0].title}' 목표 달성을 축하해요!" +
                     (f" 그 외 {len(completed)-1}개 목표도 달성했어요." if len(completed)>1 else ""))
    if current is None:
        if not collecting_answer:
            parts.append(FIRST_QUESTION)
    else:
        parts.append(f"'{current.name}' 학기 정보를 그대로 사용할게요. 기존 목표는 유지하고, 새로운 목표를 추가하고 싶다면 알려주세요! 학기 정보가 달라졌다면 ‘학기 정보 수정’이라고 말해 주세요.")
    return current, events, " ".join(parts)
