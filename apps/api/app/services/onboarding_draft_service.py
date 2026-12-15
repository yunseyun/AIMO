"""Independent draft ledger. JSON in Conversation is a compatibility collection cache.

All mutation functions run in the conversation service transaction, after successful CAS.
No LLM or caller-provided action payload can write a confirmation result.
"""
from copy import deepcopy
from datetime import UTC, datetime

from app.errors import ConflictError, NotFoundError
from app.models import Message, OnboardingDraft
from app.repositories import onboarding_draft_repository as repo
from app.schemas.conversation import OnboardingDraftStatusOut

KEYS = ('semester_collection', 'semester_review', 'goal_draft')


def entries(state):
    result = {}
    for key in KEYS:
        raw = state.get(key)
        if isinstance(raw, dict) and raw.get('draft_id'):
            result[raw['draft_id']] = (key, raw)
    return result


def normalize(state, blocks=()):
    """One pending card per conversation. A newly presented card supersedes the other kind."""
    active = entries(state)
    if len(active) <= 1:
        return state
    refs = [b.ref.get('draft_id') for b in blocks if b.type in ('goal_card', 'semester_card')
            and b.ref.get('status') == 'pending']
    keep = next((did for did in reversed(refs) if did in active), None)
    if keep is None:
        raise ConflictError('여러 초안이 동시에 존재합니다. 최신 카드를 다시 생성해 주세요.')
    state = deepcopy(state)
    for did, (key, _) in active.items():
        if did != keep:
            state[key] = None
            if key == 'goal_draft':
                state.setdefault('goal_context', {})['pending_plan'] = None
                state['goal_context']['draft_presented'] = False
    return state


def metadata(key, raw):
    if key == 'goal_draft':
        snap = raw['snapshot']
        return 'goal', snap['semester_id'], {k: snap[k] for k in ('semester_id', 'semester_start', 'semester_end')}, snap['plan_version']
    if key == 'semester_review':
        return 'semester', raw['semester_id'], raw['base'], None
    return 'semester', None, None, None


async def sync(db, conversation_id, state, message=None, *, decision=None):
    """Reconcile after state CAS and assistant write. Terminal rows are immutable."""
    active = entries(state)
    if len(active) > 1:
        raise ConflictError('여러 초안을 동시에 확정할 수 없습니다.')
    decisions = {}
    if message is not None:
        for block in message.ui_blocks:
            ref = block.get('ref', {})
            kind = {'semester_card': 'semester', 'goal_card': 'goal'}.get(block.get('type'))
            if kind and ref.get('status') in ('saved', 'rejected') and ref.get('draft_id'):
                decisions[ref['draft_id']] = (kind, ref)
    # Only the server action handlers can authorize terminal saved/rejected cards.
    # A generated assistant message cannot finalize a draft merely by claiming success.
    if decision is None and decisions or decision is not None and (
            len(decisions) != 1 or decision[0] not in decisions or decisions[decision[0]][1]['status'] != decision[1]):
        raise ConflictError('승인되지 않은 초안 처리 결과입니다.')
    now = datetime.now(UTC)
    for row in await repo.pending(db, conversation_id):
        if row.draft_id in active:
            if row.payload != active[row.draft_id][1] or row.draft_id in decisions:
                raise ConflictError('초안 원본과 대화 상태가 일치하지 않습니다.')
            continue
        outcome = decisions.pop(row.draft_id, None)
        row.status = 'superseded'
        row.decided_at = now
        if outcome:
            kind, ref = outcome
            if kind != row.kind:
                raise ConflictError('초안 종류가 일치하지 않습니다.')
            row.status = ref['status']
            row.decision_message_id = message.id
            if row.status == 'saved':
                field = 'semester_id' if row.kind == 'semester' else 'goal_ids'
                row.result = {field: ref[field]}
    if decisions:
        raise ConflictError('확정 또는 취소할 원장 초안을 찾을 수 없습니다.')
    # Close the previous pending row before inserting a new one (partial unique index).
    await db.flush()
    for did, (key, raw) in active.items():
        row = await repo.get(db, conversation_id, did)
        if row is not None:
            if row.status != 'pending' or row.payload != raw:
                raise ConflictError('종료되거나 변경된 초안을 다시 사용할 수 없습니다.')
            continue
        # New drafts require an actual pending card from this turn.
        if message is None or not any(b.get('type') == ('goal_card' if key == 'goal_draft' else 'semester_card')
                and b.get('ref', {}).get('draft_id') == did and b['ref'].get('status') == 'pending' for b in message.ui_blocks):
            raise ConflictError('초안에 대응하는 카드를 찾을 수 없습니다.')
        kind, sid, snapshot, version = metadata(key, raw)
        db.add(OnboardingDraft(draft_id=did, conversation_id=conversation_id, kind=kind,
            semester_id=sid, payload=deepcopy(raw), base_semester_snapshot=deepcopy(snapshot),
            base_plan_version=version, status='pending'))
    await db.flush()


async def require(db, conv, draft_id, kind, *, allow_saved=False):
    row = await repo.get(db, conv.id, draft_id)
    if row is None or row.kind != kind or (row.status != 'pending' and not (allow_saved and row.status == 'saved')):
        raise ConflictError('현재 처리 가능한 초안이 아닙니다. 최신 카드를 확인해 주세요.')
    if row.status == 'pending':
        entry = entries(conv.agent_state).get(draft_id)
        if entry is None or metadata(*entry)[0] != row.kind or entry[1] != row.payload:
            raise ConflictError('초안 원본과 대화 상태가 일치하지 않습니다.')
    return row


async def receipt(db, row):
    msg = await db.get(Message, row.decision_message_id) if row.decision_message_id else None
    if msg is None or msg.conversation_id != row.conversation_id or msg.role != 'assistant':
        raise ConflictError('초안 처리 결과를 복원할 수 없습니다.')
    if not any(b.get('type') == f'{row.kind}_card' and b.get('ref', {}).get('draft_id') == row.draft_id
               and b['ref'].get('status') == row.status
               and (row.status != 'saved' or all(b['ref'].get(k) == v for k, v in (row.result or {}).items()))
               for b in msg.ui_blocks):
        raise ConflictError('초안 처리 메시지와 원장이 일치하지 않습니다.')
    return msg


async def status(db, conv, draft_id):
    row = await repo.get(db, conv.id, draft_id)
    if row is None:
        raise NotFoundError('온보딩 초안을 찾을 수 없습니다.')
    return OnboardingDraftStatusOut(draft_id=row.draft_id, kind=row.kind, status=row.status, result=row.result), row
