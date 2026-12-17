"""reward feed

Revision ID: 67d08e2f0bb3
Revises: c8f4e2219a70
Create Date: 2026-12-17 22:18:18.223722

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '67d08e2f0bb3'
down_revision: Union[str, Sequence[str], None] = 'c8f4e2219a70'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_TYPES = "reward_type IN ('task', 'milestone', 'goal', 'weekly_review')"
NEW_TYPES = "reward_type IN ('task', 'milestone', 'goal', 'weekly_review', 'feed')"


def upgrade() -> None:
    """먹이주기(feed): 보상 대상 종류에 feed를 더하고, 유니크를 사용자 단위로 바꾼다.
    기존 종류의 target_id는 전역 ID라 사용자를 붙여도 기존 행은 그대로 유일하다."""
    with op.batch_alter_table("reward_targets") as batch:
        batch.drop_constraint("uq_reward_targets_type_target", type_="unique")
        batch.create_unique_constraint("uq_reward_targets_user_type_target", ["user_id", "reward_type", "target_id"])
        batch.drop_constraint(op.f("ck_reward_targets_reward_type_valid"), type_="check")
        batch.create_check_constraint("reward_type_valid", NEW_TYPES)


def downgrade() -> None:
    """먹이 거래를 지우고 잔액을 돌려놓은 뒤 이전 제약으로 되돌린다."""
    bind = op.get_bind()
    feed = sa.text("select t.user_id, count(x.id) from reward_targets t join reward_transactions x "
                   "on x.reward_target_id = t.id where t.reward_type = 'feed' group by t.user_id")
    for user_id, n in bind.execute(feed).all():
        bind.execute(sa.text("update users set acorn_balance = acorn_balance + :n where id = :u"), {"n": n, "u": user_id})
    bind.execute(sa.text("delete from reward_transactions where reward_target_id in "
                         "(select id from reward_targets where reward_type = 'feed')"))
    bind.execute(sa.text("delete from reward_targets where reward_type = 'feed'"))
    with op.batch_alter_table("reward_targets") as batch:
        batch.drop_constraint("uq_reward_targets_user_type_target", type_="unique")
        batch.create_unique_constraint("uq_reward_targets_type_target", ["reward_type", "target_id"])
        batch.drop_constraint(op.f("ck_reward_targets_reward_type_valid"), type_="check")
        batch.create_check_constraint("reward_type_valid", OLD_TYPES)
