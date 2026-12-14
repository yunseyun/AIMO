from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import ArchiveMixin, Base, TimestampMixin


class Milestone(ArchiveMixin, TimestampMixin, Base):
    __tablename__ = "milestones"
    __table_args__ = (CheckConstraint("month_index >= 1", name="month_index_positive"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # 목표 안에서 첫 달 = 1
    month_index: Mapped[int] = mapped_column(Integer, nullable=False)
    completion_criteria: Mapped[str | None] = mapped_column(Text)
    # 값 목록은 미확정 ("todo"만 api-spec 예시로 확정)
    status: Mapped[str] = mapped_column(String(20), default="todo", server_default="todo", nullable=False)
    # 사용자가 결과물 완성을 확인한 시각 (status = "done"). 미달성이면 NULL
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    goal: Mapped["Goal"] = relationship(back_populates="milestones")  # noqa: F821
    tasks: Mapped[list["Task"]] = relationship(back_populates="milestone")  # noqa: F821
