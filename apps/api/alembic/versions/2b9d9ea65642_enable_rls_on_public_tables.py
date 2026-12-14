"""enable rls on public tables

Revision ID: 2b9d9ea65642
Revises: 7ea5712bc97a
Create Date: 2026-12-13 23:51:46.011192

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2b9d9ea65642'
down_revision: Union[str, Sequence[str], None] = '7ea5712bc97a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# 지금까지 만든 테이블. 이후 새 테이블은 그 테이블을 만드는 마이그레이션에서 RLS를 켠다 (docs/conventions.md)
TABLES = [
    "alembic_version", "users", "semesters", "goals", "milestones", "tasks",
    "availability_patterns", "weekly_availabilities", "availability_changes", "progress_events",
    "change_proposals", "change_logs", "memories", "conversations", "messages",
    "reward_targets", "reward_transactions", "weekly_reviews",
]


def upgrade() -> None:
    """Supabase는 public 테이블을 REST(anon 키)로 노출한다. RLS를 켜고 정책을 두지 않아 그 경로를 막는다.
    백엔드는 테이블 소유자(postgres)로 접속하므로 RLS의 영향을 받지 않는다. SQLite(로컬)에는 RLS가 없어 건너뛴다."""
    if op.get_bind().dialect.name != "postgresql":
        return
    for t in TABLES:
        op.execute(f'ALTER TABLE "{t}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for t in TABLES:
        op.execute(f'ALTER TABLE "{t}" DISABLE ROW LEVEL SECURITY')
