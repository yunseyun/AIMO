from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

REWARD_TYPES = ("task", "milestone", "goal", "weekly_review", "feed")


class RewardTarget(Base):
    """보상 대상 (S-03 11번). 대상 하나에 지급·회수 거래를 차례로 연결한다."""

    __tablename__ = "reward_targets"
    __table_args__ = (
        # 사용자 단위. feed는 사용자마다 target_id 0인 대상 하나에 먹이 거래를 모은다
        UniqueConstraint("user_id", "reward_type", "target_id", name="uq_reward_targets_user_type_target"),
        CheckConstraint("reward_type IN ('task', 'milestone', 'goal', 'weekly_review', 'feed')", name="reward_type_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    reward_type: Mapped[str] = mapped_column(String(20), nullable=False)
    # 작업·마일스톤·목표·주간 회고의 ID. feed는 0
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)


class RewardTransaction(Base):
    """지급·회수 거래. (대상, 원인) 조합은 한 번만 처리해 재시도해도 중복 지급하지 않는다."""

    __tablename__ = "reward_transactions"
    __table_args__ = (UniqueConstraint("reward_target_id", "cause", name="uq_reward_transactions_target_cause"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reward_target_id: Mapped[int] = mapped_column(ForeignKey("reward_targets.id"), index=True, nullable=False)
    # 원인: "progress_event:5"(작업 완료·정정·취소), "achieved"(달성 확인·회고 1회 지급), "feed:<uuid>"(먹이주기 1회)
    cause: Mapped[str] = mapped_column(String(50), nullable=False)
    minutes_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    acorn_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
