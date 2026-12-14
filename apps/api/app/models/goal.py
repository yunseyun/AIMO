from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import ArchiveMixin, Base, TimestampMixin


class Goal(ArchiveMixin, TimestampMixin, Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    completion_criteria: Mapped[str | None] = mapped_column(Text)
    # NULL = 마감 미정. 학기 종료일을 자동으로 넣지 않는다.
    deadline: Mapped[date | None] = mapped_column(Date)
    # 값 목록은 미확정 ("active"만 api-spec 예시로 확정) → DB 제약 없이 문자열로 둔다
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", nullable=False)
    # 사용자가 결과물 완성을 확인한 시각 (status = "done"). 미달성이면 NULL
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="goals")  # noqa: F821
    semester: Mapped["Semester"] = relationship(back_populates="goals")  # noqa: F821
    milestones: Mapped[list["Milestone"]] = relationship(  # noqa: F821
        back_populates="goal", order_by="Milestone.month_index"
    )
    tasks: Mapped[list["Task"]] = relationship(back_populates="goal")  # noqa: F821
