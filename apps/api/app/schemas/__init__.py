from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------- 목표 / 로드맵 ----------
class MilestoneIn(BaseModel):
    title: str
    month_index: int = 1


class TaskIn(BaseModel):
    title: str
    est_minutes: int = Field(gt=0)
    milestone_index: int | None = None  # milestones 배열의 인덱스
    done_criteria: str = ""


class GoalCreate(BaseModel):
    """B2(AI)가 만든 목표 초안 JSON을 그대로 저장하는 입력 형식."""

    title: str
    description: str = ""
    completion_criteria: str = ""
    deadline: date | None = None
    milestones: list[MilestoneIn] = []
    tasks: list[TaskIn] = []


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    completion_criteria: str
    deadline: date | None
    status: str


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    goal_id: int
    milestone_id: int | None
    title: str
    est_minutes: int
    done_criteria: str
    status: str
    progress_percent: int


class MilestoneOut(BaseModel):
    id: int
    title: str
    month_index: int
    status: str
    tasks: list[TaskOut]


class RoadmapOut(BaseModel):
    goal: GoalOut
    milestones: list[MilestoneOut]
    unassigned_tasks: list[TaskOut]


# ---------- 실행 기록 ----------
class ProgressIn(BaseModel):
    status: Literal["done", "partial", "postponed", "skipped"]
    percent: int | None = Field(default=None, ge=0, le=100)  # partial일 때 기본 50
    note: str = ""
    reason: str = ""


class ProgressOut(BaseModel):
    task: TaskOut
    event_id: int


# ---------- 가용 시간 / 부하 ----------
class AvailabilityIn(BaseModel):
    available_minutes: int = Field(gt=0)
    buffer_ratio: float = Field(default=0.2, ge=0, lt=1)


class LoadOut(BaseModel):
    available_minutes: int | None
    usable_minutes: int | None  # 여유 시간(buffer) 제외
    remaining_minutes: int
    overload_minutes: int | None  # None = 가용 시간을 몰라 검증 불가
    feasible: bool | None


# ---------- 재계획 ----------
class ChangeItem(BaseModel):
    task_id: int
    action: Literal["postpone", "set_minutes"]
    new_est_minutes: int | None = Field(default=None, gt=0)


class ProposalCreate(BaseModel):
    """B2(AI)가 만든 조정안. 서버가 영향(impact)을 계산하고 pending으로 저장한다."""

    reason: str
    changes: list[ChangeItem] = []
    new_available_minutes: int | None = Field(default=None, gt=0)


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    reason: str
    changes: list[dict]
    new_available_minutes: int | None
    impact: dict
    created_at: datetime | None
    decided_at: datetime | None


class ChangeLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proposal_id: int
    task_id: int | None
    field: str
    before: str
    after: str
