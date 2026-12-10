from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.task import TaskOut

RecordStatus = Literal["done", "partial", "postponed", "skipped"]


class _ProgressFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RecordStatus
    # 보고 시점의 전체 진행률. partial은 1~99 필수, done은 생략 시 100, postponed·skipped는 보내지 않는다(기존 진행률 유지)
    percent: int | None = None
    note: str | None = None
    reason: str | None = None  # 사용자가 직접 말한 사유만
    actual_minutes: int | None = Field(default=None, ge=0)  # 모르면 null

    @model_validator(mode="after")
    def _percent_rule(self):
        if self.status == "partial":
            if self.percent is None or not 1 <= self.percent <= 99:
                raise ValueError("partial은 1~99 사이 정수 percent가 필요합니다.")
        elif self.status == "done":
            if self.percent not in (None, 100):
                raise ValueError("done의 percent는 생략하거나 100이어야 합니다.")
        elif self.percent is not None:
            raise ValueError(f"{self.status}는 percent를 보내지 않습니다 (기존 진행률 유지).")
        return self


class ProgressIn(_ProgressFields):
    """POST /tasks/{id}/progress"""

    performed_on: date | None = None  # 생략 시 입력 당시 한국 날짜


class CorrectionIn(_ProgressFields):
    """POST /tasks/{id}/progress/{event_id}/corrections — 원래 performed_on을 유지한다."""


class ProgressEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    status: str
    percent: int
    note: str | None
    reason: str | None
    actual_minutes: int | None
    performed_on: date
    recorded_at: datetime
    corrects_event_id: int | None


class ProgressResult(BaseModel):
    task: TaskOut
    event_id: int
