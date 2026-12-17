"""Independent onboarding draft ledger with conservative legacy backfill.

Revision ID: c8f4e2219a70
Revises: b9f41d207ce3
"""
from alembic import op
import sqlalchemy as sa

revision = 'c8f4e2219a70'
down_revision = 'b9f41d207ce3'
branch_labels = None
depends_on = None


def _backfill(bind):
    # Historical cards retain their display payload. Only the current complete
    # collection JSON contains the full executable draft. Never reopen old cards.
    md = sa.MetaData()
    convs = sa.Table('conversations', md, autoload_with=bind)
    msgs = sa.Table('messages', md, autoload_with=bind)
    drafts = sa.Table('onboarding_drafts', md, autoload_with=bind)
    for conv in bind.execute(sa.select(convs.c.id, convs.c.agent_state, convs.c.state_version)).mappings().all():
        state = dict(conv['agent_state'] or {})
        active = {}
        for key in ('semester_collection', 'semester_review', 'goal_draft'):
            raw = state.get(key)
            if isinstance(raw, dict) and raw.get('draft_id'):
                active[raw['draft_id']] = (key, raw)
        cards = {}
        for msg in bind.execute(sa.select(msgs).where(msgs.c.conversation_id == conv['id'], msgs.c.role == 'assistant').order_by(msgs.c.id)).mappings():
            for block in msg['ui_blocks'] or []:
                ref = block.get('ref', {})
                kind = {'semester_card': 'semester', 'goal_card': 'goal'}.get(block.get('type'))
                did = ref.get('draft_id')
                if not kind or not isinstance(did, str) or not did or len(did) > 100 or ref.get('status') not in ('pending', 'saved', 'rejected'):
                    continue
                if did not in cards:
                    cards[did] = dict(kind=kind, first=msg['created_at'], payload=ref, latest=msg, ref=ref)
                else:
                    card = cards[did]
                    if card['ref']['status'] in ('saved', 'rejected'):
                        continue
                    card.update(latest=msg, ref=ref)
        # At most one live card. A legacy conversation could have two: retain
        # the latest displayed pending card, close the rest, never touch domain rows.
        eligible = [did for did in active if did in cards and cards[did]['ref']['status'] == 'pending']
        keep = max(eligible, key=lambda did: cards[did]['latest']['id'], default=None)
        if set(active) != ({keep} if keep else set()):
            for did, (key, _) in active.items():
                if did != keep:
                    state[key] = None
                    if key == 'goal_draft':
                        state.setdefault('goal_context', {})['pending_plan'] = None
                        state['goal_context']['draft_presented'] = False
            bind.execute(convs.update().where(convs.c.id == conv['id']).values(agent_state=state, state_version=conv['state_version']+1))
        for did, card in cards.items():
            kind, ref, latest = card['kind'], card['ref'], card['latest']
            status = ref['status']
            payload, sid, base, version, result, receipt = card['payload'], None, None, None, None, None
            if status == 'pending':
                status = 'pending' if did == keep else 'superseded'
            elif status == 'saved':
                field = 'semester_id' if kind == 'semester' else 'goal_ids'
                if state.get(kind + '_confirmations', {}).get(did) != latest['id'] or field not in ref:
                    raise RuntimeError(f'Cannot verify legacy confirmation receipt: {did}')
                result, receipt = {field: ref[field]}, latest['id']
            elif status == 'rejected':
                receipt = latest['id']
            if did == keep:
                key, payload = active[did]
                if key == 'goal_draft':
                    snap = payload['snapshot']
                    sid, version = snap['semester_id'], snap['plan_version']
                    base = {k: snap[k] for k in ('semester_id', 'semester_start', 'semester_end')}
                elif key == 'semester_review':
                    sid, base = payload['semester_id'], payload['base']
            bind.execute(drafts.insert().values(draft_id=did, conversation_id=conv['id'], kind=kind,
                semester_id=sid, payload=payload, base_semester_snapshot=base, base_plan_version=version,
                status=status, result=result, decision_message_id=receipt, created_at=card['first'],
                decided_at=None if status in ('pending', 'superseded') else latest['created_at']))


def upgrade():
    op.create_table('onboarding_drafts',
        sa.Column('draft_id', sa.String(100), primary_key=True),
        sa.Column('conversation_id', sa.Integer(), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(10), nullable=False),
        sa.Column('semester_id', sa.Integer(), sa.ForeignKey('semesters.id')),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('base_semester_snapshot', sa.JSON()),
        sa.Column('base_plan_version', sa.Integer()),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('result', sa.JSON()),
        sa.Column('decision_message_id', sa.Integer(), sa.ForeignKey('messages.id', ondelete='SET NULL')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind IN ('semester', 'goal')", name='kind_valid'),
        sa.CheckConstraint("status IN ('pending', 'saved', 'superseded', 'rejected')", name='status_valid'))
    op.create_index('ix_onboarding_drafts_conversation_id', 'onboarding_drafts', ['conversation_id'])
    _backfill(op.get_bind())
    op.create_index("uq_onboarding_drafts_pending_conversation", "onboarding_drafts", ["conversation_id"],
        unique=True, sqlite_where=sa.text("status = 'pending'"), postgresql_where=sa.text("status = 'pending'"))
    if op.get_bind().dialect.name == 'postgresql':
        op.execute('ALTER TABLE "onboarding_drafts" ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table('onboarding_drafts')
