from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Memory(TimestampMixin, Base):
    """개인화 기억. kind: stated(사용자가 직접 말함) / inferred(기록에서 추론, 확인 전까지 가설).
    status: active(추천에 사용) / off(보관하되 추천 제외)."""

    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint("kind IN ('stated', 'inferred')", name="kind_valid"),
        CheckConstraint("status IN ('active', 'off')", name="status_valid"),
        CheckConstraint("sample_size IS NULL OR sample_size >= 0", name="sample_size_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str | None] = mapped_column(String(200))  # 적용 범위 (예: 코딩 작업)
    source: Mapped[str] = mapped_column(String(50), nullable=False)  # 예: user_message
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)  # 예: [{"message_id": 21}]
    sample_size: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="active", server_default="active")
    last_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
