from datetime import date, datetime

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

AVAILABILITY_SOURCES = ("pattern", "last_week", "user", "chat")
_SOURCES_SQL = ", ".join(f"'{s}'" for s in AVAILABILITY_SOURCES)


class AvailabilityPattern(TimestampMixin, Base):
    """온보딩 기본 패턴: 평일·주말 하루 가용 분. 사용자당 한 행."""

    __tablename__ = "availability_patterns"
    __table_args__ = (
        CheckConstraint("weekday_minutes >= 0", name="weekday_non_negative"),
        CheckConstraint("weekend_minutes >= 0", name="weekend_non_negative"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    weekday_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    weekend_minutes: Mapped[int] = mapped_column(Integer, nullable=False)


class WeeklyAvailability(TimestampMixin, Base):
    """주차별 가용 시간. (user_id, week_start) 당 한 행."""

    __tablename__ = "weekly_availabilities"
    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_weekly_availabilities_user_week"),
        CheckConstraint("minutes >= 0", name="minutes_non_negative"),
        CheckConstraint(f"source IN ({_SOURCES_SQL})", name="source_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AvailabilityChange(Base):
    """가용 시간 변경 이력 ([실행 취소]용). before_* 가 NULL이면 변경 전 행이 없었다는 뜻."""

    __tablename__ = "availability_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    # set(PUT) · confirm([좋아]) · undo(실행 취소)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    before_minutes: Mapped[int | None] = mapped_column(Integer)
    before_source: Mapped[str | None] = mapped_column(String(20))
    before_confirmed: Mapped[bool | None] = mapped_column(Boolean)
    after_minutes: Mapped[int | None] = mapped_column(Integer)
    after_source: Mapped[str | None] = mapped_column(String(20))
    after_confirmed: Mapped[bool | None] = mapped_column(Boolean)
    # 이 변경을 취소한 undo 이력 ID (취소됐으면 다시 취소할 수 없다)
    undone_by_id: Mapped[int | None] = mapped_column(ForeignKey("availability_changes.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
