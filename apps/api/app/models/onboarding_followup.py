"""사용자별 후속 질문 처리 원장. 대화 삭제와 독립적으로 유지한다."""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OnboardingFollowup(Base):
    __tablename__ = "onboarding_followups"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "target_id", name="uq_onboarding_followups_event"),
        CheckConstraint("kind IN ('goal_completed', 'semester_ended')", name="kind_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
