from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("plan_version >= 0", name="plan_version_non_negative"),
        CheckConstraint("reward_task_minutes >= 0", name="reward_task_minutes_non_negative"),
    )

    # Supabase 인증 사용자 UUID 문자열
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(100))
    # 작업 배정·예상 시간·진행률·가용 시간이 바뀔 때마다 1씩 증가 (재계획 충돌 검사용)
    plan_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    # 도토리 (S-03 11번). 보상 자격이 있는 완료 작업의 고정 예상 분 합계와 현재 잔액. 사용자 행을 잠그고 갱신한다
    reward_task_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    acorn_balance: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    semesters: Mapped[list["Semester"]] = relationship(back_populates="user")  # noqa: F821
    goals: Mapped[list["Goal"]] = relationship(back_populates="user")  # noqa: F821
