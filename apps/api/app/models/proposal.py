from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

PROPOSAL_STATUSES = ("pending", "approved", "rejected", "reverted")


class ChangeProposal(Base):
    """AI가 제안한 작업 재배치. pending 동안에는 작업을 바꾸지 않는다."""

    __tablename__ = "change_proposals"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'reverted')", name="status_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    # 생성 시점의 User.plan_version. 승인 때 현재 버전과 다르면 409
    base_plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 승인 직후의 User.plan_version. 되돌리기 때 현재 버전과 같아야 한다 (이후 변경이 없음)
    approved_plan_version: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    impact: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChangeLog(Base):
    """승인(또는 되돌리기)으로 실제 바뀐 필드의 이전·이후 값."""

    __tablename__ = "change_logs"
    __table_args__ = (CheckConstraint("kind IN ('apply', 'revert')", name="kind_valid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("change_proposals.id"), index=True, nullable=False)
    # apply = 승인 반영, revert = 재계획 되돌리기
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="apply", server_default="apply")
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id"))
    field: Mapped[str] = mapped_column(String(50), nullable=False)
    before: Mapped[Any] = mapped_column(JSON)
    after: Mapped[Any] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
