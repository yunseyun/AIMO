from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.task import TASK_STATUSES

_STATUSES_SQL = ", ".join(f"'{s}'" for s in TASK_STATUSES)


class ProgressEvent(Base):
    """실행 기록(이력). 정정·취소도 원본을 지우지 않고 새 이벤트로 추가한다."""

    __tablename__ = "progress_events"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUSES_SQL})", name="status_valid"),
        CheckConstraint("percent BETWEEN 0 AND 100", name="percent_range"),
        CheckConstraint("actual_minutes IS NULL OR actual_minutes >= 0", name="actual_minutes_non_negative"),
        CheckConstraint("kind IN ('record', 'correction', 'undo')", name="kind_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    # 이 이벤트 적용 후의 작업 상태와 전체 진행률
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    percent: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    # 사용자가 직접 말한 사유만
    reason: Mapped[str | None] = mapped_column(Text)
    actual_minutes: Mapped[int | None] = mapped_column(Integer)
    # 실제로 작업한 한국 날짜 / 서버 접수 시각(UTC)
    performed_on: Mapped[date] = mapped_column(Date, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # 정정·취소 대상 이벤트
    corrects_event_id: Mapped[int | None] = mapped_column(ForeignKey("progress_events.id"))
    # 이 이벤트 직전의 작업 상태 (취소·정정 시 복원용)
    prev_status: Mapped[str] = mapped_column(String(20), nullable=False)
    prev_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    prev_week_start: Mapped[date | None] = mapped_column(Date)
