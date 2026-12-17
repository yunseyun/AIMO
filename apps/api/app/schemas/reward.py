from pydantic import BaseModel

from app.schemas.common import UtcDatetime


class RewardHistoryItem(BaseModel):
    id: int
    reward_type: str  # task · milestone · goal · weekly_review · feed(먹이주기)
    target_id: int  # feed는 0
    cause_event_id: int | None = None  # 작업 실행 기록 ID, 달성·회고는 null
    minutes_delta: int  # 작업 보상 누적 분의 증감 (달성·회고 보상은 0)
    acorn_delta: int  # 지급은 양수, 회수·먹이주기는 음수
    created_at: UtcDatetime


class RewardsOut(BaseModel):
    acorns: int  # 현재 도토리 잔액. 먹이를 준 뒤 완료 취소로 회수하면 음수일 수 있다
    task_minutes: int  # 보상 자격이 있는 완료 작업의 고정 예상 분 합계
    carry_minutes: int  # 다음 도토리까지 쌓인 분 (task_minutes % 30)
    history: list[RewardHistoryItem]  # 최근 거래부터


class FeedOut(BaseModel):
    acorns: int  # 먹이를 준 뒤 남은 잔액
