from datetime import datetime

from sqlalchemy import DateTime, MetaData, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# 제약 이름 규칙: Alembic autogenerate·SQLite batch 모드에서 이름 없는 제약을 다룰 수 있게 한다.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    """생성·수정 시각 (UTC)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ArchiveMixin:
    """보관(archive) 상태. 보관한 항목은 목록·로드맵·부하에서 빠지고, 실행 기록·이력은 그대로 남는다.
    archive_group_id는 함께 보관한 묶음 ID로, 복원할 때 같은 묶음만 되살린다 (응답에 노출하지 않음)."""

    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archive_group_id: Mapped[str | None] = mapped_column(String(32))
