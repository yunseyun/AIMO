"""Persist onboarding followup delivery per user and event.

Revision ID: b9f41d207ce3
Revises: ae12b6f904d1
"""
from alembic import op
import sqlalchemy as sa

revision = "b9f41d207ce3"
down_revision = "ae12b6f904d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "onboarding_followups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="SET NULL")),
        sa.UniqueConstraint("user_id", "kind", "target_id", name="uq_onboarding_followups_event"),
        sa.CheckConstraint("kind IN ('goal_completed', 'semester_ended')", name="kind_valid"),
    )
    op.create_index("ix_onboarding_followups_user_id", "onboarding_followups", ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE "onboarding_followups" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table("onboarding_followups")
