"""All callers must own the conversation and hold its write transaction/CAS lock."""
from sqlalchemy import delete, select
from app.models import OnboardingDraft


async def get(db, conversation_id, draft_id):
    return (await db.execute(select(OnboardingDraft).where(
        OnboardingDraft.conversation_id == conversation_id,
        OnboardingDraft.draft_id == draft_id))).scalar_one_or_none()


async def pending(db, conversation_id):
    return (await db.execute(select(OnboardingDraft).where(
        OnboardingDraft.conversation_id == conversation_id,
        OnboardingDraft.status == 'pending'))).scalars().all()


async def delete_for_conversation(db, conversation_id):
    await db.execute(delete(OnboardingDraft).where(OnboardingDraft.conversation_id == conversation_id))
