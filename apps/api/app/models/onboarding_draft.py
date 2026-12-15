"""Server-owned onboarding draft ledger. Conversation deletion removes its drafts."""
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OnboardingDraft(Base):
    __tablename__ = "onboarding_drafts"
    __table_args__ = (
        CheckConstraint("kind IN ('semester', 'goal')", name="kind_valid"),
        CheckConstraint("status IN ('pending', 'saved', 'superseded', 'rejected')", name="status_valid"),
        Index("uq_onboarding_drafts_pending_conversation", "conversation_id", unique=True,
              sqlite_where=text("status = 'pending'"), postgresql_where=text("status = 'pending'")),
    )

    draft_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    semester_id: Mapped[int | None] = mapped_column(ForeignKey("semesters.id"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    base_semester_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    base_plan_version: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    decision_message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
