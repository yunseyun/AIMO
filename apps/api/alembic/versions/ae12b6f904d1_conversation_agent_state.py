"""Add versioned conversation collection state.

Revision ID: ae12b6f904d1
Revises: 2b9d9ea65642
"""
from alembic import op
import sqlalchemy as sa

revision = "ae12b6f904d1"
down_revision = "2b9d9ea65642"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column(
        "agent_state", sa.JSON(), nullable=False, server_default=sa.text("'{}'"),
    ))
    op.add_column("conversations", sa.Column(
        "state_version", sa.Integer(), nullable=False, server_default=sa.text("0"),
    ))


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("state_version")
        batch.drop_column("agent_state")
