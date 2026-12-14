from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import UtcDatetime
from app.schemas.task import TaskOut, check_monday

Title = Field(min_length=1, max_length=200)


class MilestoneIn(BaseModel):
    title: str = Title
    month_index: int = Field(ge=1)  # 목표 안에서 첫 달 = 1
    completion_criteria: str


class GoalTaskIn(BaseModel):
    title: str = Title
    est_minutes: int = Field(ge=0)
    done_criteria: str
    milestone_index: int | None = None  # 이 요청의 milestones 배열 인덱스 (0부터)
    week_start: date | None = None  # 배정할 주의 월요일

    _monday = field_validator("week_start")(check_monday)


class GoalCreate(BaseModel):
    title: str = Title
    description: str | None = None
    completion_criteria: str | None = None
    deadline: date | None = None  # null = 마감 미정
    milestones: list[MilestoneIn] = []
    tasks: list[GoalTaskIn] = []

    @model_validator(mode="after")
    def _milestone_index_in_range(self):
        for t in self.tasks:
            if t.milestone_index is not None and not 0 <= t.milestone_index < len(self.milestones):
                raise ValueError(f"milestone_index {t.milestone_index}가 milestones 범위를 벗어났습니다.")
        return self


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    semester_id: int
    title: str
    description: str | None
    completion_criteria: str | None
    deadline: date | None
    status: str
    completed_at: UtcDatetime | None = None
    archived_at: UtcDatetime | None = None


class MilestoneWithTasks(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    goal_id: int
    title: str
    month_index: int
    completion_criteria: str | None
    status: str
    completed_at: UtcDatetime | None = None
    archived_at: UtcDatetime | None = None
    tasks: list[TaskOut]


class RoadmapOut(BaseModel):
    goal: GoalOut
    milestones: list[MilestoneWithTasks]
    unassigned_tasks: list[TaskOut]  # milestone_id가 null인 작업



def _reject_null(names: tuple[str, ...]):
    def check(cls, v, info):
        if v is None and info.field_name in names:
            raise ValueError("null로 비울 수 없는 필드입니다.")
        return v

    return field_validator(*names, mode="before")(classmethod(check))


class GoalUpdate(BaseModel):
    """PATCH /goals/{id}. 보낸 필드만 수정한다. 마감·우선순위는 이 경로에서 받지 않는다(다른 필드는 422)."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    completion_criteria: str | None = None

    _not_null = _reject_null(("title",))


class MilestoneCreate(MilestoneIn):
    """POST /goals/{id}/milestones"""


class MilestoneUpdate(BaseModel):
    """PATCH /milestones/{id}. 보낸 필드만 수정한다."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default=None, min_length=1, max_length=200)
    month_index: int = Field(default=None, ge=1)
    completion_criteria: str = Field(default=None)

    _not_null = _reject_null(("title", "month_index", "completion_criteria"))


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    goal_id: int
    title: str
    month_index: int
    completion_criteria: str | None
    status: str
    completed_at: UtcDatetime | None = None
    archived_at: UtcDatetime | None = None
