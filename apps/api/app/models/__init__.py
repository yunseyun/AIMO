"""모든 모델을 import해 Base.metadata에 등록한다 (Alembic autogenerate용)."""

from app.models.availability import (
    AVAILABILITY_SOURCES,
    AvailabilityChange,
    AvailabilityPattern,
    WeeklyAvailability,
)
from app.models.conversation import MESSAGE_ROLES, Conversation, Message
from app.models.goal import Goal
from app.models.onboarding_draft import OnboardingDraft
from app.models.onboarding_followup import OnboardingFollowup
from app.models.memory import Memory
from app.models.milestone import Milestone
from app.models.progress import ProgressEvent
from app.models.proposal import PROPOSAL_STATUSES, ChangeLog, ChangeProposal
from app.models.review import WeeklyReview
from app.models.reward import REWARD_TYPES, RewardTarget, RewardTransaction
from app.models.semester import Semester
from app.models.task import TASK_STATUSES, Task
from app.models.user import User

__all__ = [
    "AVAILABILITY_SOURCES",
    "AvailabilityChange",
    "AvailabilityPattern",
    "WeeklyAvailability",
    "ChangeLog", "ChangeProposal", "Conversation", "Goal", "MESSAGE_ROLES", "Message", "Memory", "OnboardingDraft", "OnboardingFollowup", "Milestone", "PROPOSAL_STATUSES", "ProgressEvent", "REWARD_TYPES", "RewardTarget", "RewardTransaction", "Semester", "TASK_STATUSES", "Task", "User", "WeeklyReview"]
