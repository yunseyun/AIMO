from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import UtcDatetime

TaskStatus = Literal["todo", "partial", "done", "postponed", "skipped"]


def check_monday(v: date | None) -> date | None:
    if v is not None and v.weekday() != 0:
        raise ValueError("week_start는 월요일 날짜여야 합니다.")
    return v


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    goal_id: int
    milestone_id: int | None
    title: str
    est_minutes: int
    done_criteria: str | None
    week_start: date | None
    status: str
    progress_percent: int
    archived_at: UtcDatetime | None = None


class TaskCreate(BaseModel):
    """POST /goals/{id}/tasks"""

    title: str = Field(min_length=1, max_length=200)
    est_minutes: int = Field(ge=0)
    done_criteria: str
    milestone_id: int | None = None  # 같은 목표의 마일스톤만
    week_start: date | None = None  # null = 주 미배정

    _monday = field_validator("week_start")(check_monday)


class TaskUpdate(BaseModel):
    """PATCH /tasks/{id}. 보낸 필드만 수정한다.
    예상 시간·주 배정·상태는 이 경로로 바꾸지 않는다 (조정안·실행 기록 절차) → 다른 필드는 422."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default=None, min_length=1, max_length=200)
    done_criteria: str = Field(default=None)

    @field_validator("title", "done_criteria", mode="before")
    @classmethod
    def _no_null(cls, v):
        if v is None:
            raise ValueError("null로 비울 수 없는 필드입니다.")
        return v
