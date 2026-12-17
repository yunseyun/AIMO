from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

MESSAGE_ROLES = ("user", "assistant")


class Conversation(TimestampMixin, Base):
    """대화 세션. updated_at은 마지막 메시지 시각으로 갱신한다 (목록 정렬용)."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    # 첫 사용자 메시지 앞부분. 목록 표시용
    title: Mapped[str | None] = mapped_column(String(100))
    # 이 대화에서 사용자가 확인 중인 조정안. 실제 승인 여부는 항상 ChangeProposal.status로 확인한다
    pending_proposal_id: Mapped[int | None] = mapped_column(ForeignKey("change_proposals.id"))
    # B2 수집 상태. 실제 확정 데이터와는 별개다.
    agent_state: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict, server_default=text("'{}'"))
    state_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))


class Message(Base):
    """사용자 발화와 AI 응답. 카드가 없으면 ui_blocks는 []."""

    __tablename__ = "messages"
    __table_args__ = (CheckConstraint("role IN ('user', 'assistant')", name="role_valid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # 예: [{"type": "replan_card", "ref": {"proposal_id": 12}}]
    ui_blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
