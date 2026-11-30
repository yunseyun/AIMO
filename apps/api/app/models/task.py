from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

TASK_STATUSES = ("todo", "partial", "done", "postponed", "skipped")


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in TASK_STATUSES) + ")", name="status_valid"
        ),
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="progress_percent_range"),
        CheckConstraint("est_minutes >= 0", name="est_minutes_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True, nullable=False)
    # NULL = 마일스톤 미연결. 연결 시 milestone.goal_id == goal_id 는 서비스에서 검증
    milestone_id: Mapped[int | None] = mapped_column(ForeignKey("milestones.id"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    est_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    done_criteria: Mapped[str | None] = mapped_column(Text)
    # 배정된 주의 월요일. NULL = 주 미배정 (월요일 검증은 서비스/스키마에서)
    week_start: Mapped[date | None] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20), default="todo", server_default="todo", nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    goal: Mapped["Goal"] = relationship(back_populates="tasks")  # noqa: F821
    milestone: Mapped["Milestone | None"] = relationship(back_populates="tasks")  # noqa: F821
