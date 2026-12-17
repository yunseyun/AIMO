"""서버가 저장한 최초 목표·계획 초안의 내부 계약."""
from datetime import date
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.goal import GoalCreate


class PlanningWeek(BaseModel):
    model_config = ConfigDict(extra="forbid")
    week_start: date
    available_minutes: int | None
    availability_confirmed: bool | None
    remaining_minutes: int = Field(ge=0)


class GoalPlanningSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    semester_id: int
    semester_start: date
    semester_end: date
    reference_date: date
    plan_version: int
    buffer_percent: int = Field(ge=0, le=100)
    weeks: list[PlanningWeek] = Field(min_length=1, max_length=2)
    preferences: list[str] = Field(default_factory=list)


class GoalOnboardingDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: str = Field(min_length=1, max_length=100)
    snapshot: GoalPlanningSnapshot
    goals: list[GoalCreate] = Field(min_length=1)
    requires_separate_confirmation: bool = False
