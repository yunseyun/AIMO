from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import UtcDatetime
from app.schemas.planning import LoadFigures
from app.schemas.task import check_monday


class ChangeIn(BaseModel):
    """지원 액션: postpone · set_minutes(new_est_minutes) · assign_week(week_start)."""

    model_config = ConfigDict(extra="forbid")

    task_id: int
    action: Literal["postpone", "set_minutes", "assign_week"]
    new_est_minutes: int | None = Field(default=None, ge=0)
    week_start: date | None = None

    _monday = field_validator("week_start")(check_monday)

    @model_validator(mode="after")
    def _required_by_action(self):
        need = {"postpone": set(), "set_minutes": {"new_est_minutes"}, "assign_week": {"week_start"}}[self.action]
        for f in ("new_est_minutes", "week_start"):
            given = getattr(self, f) is not None
            if f in need and not given:
                raise ValueError(f"{self.action}에는 {f}가 필요합니다.")
            if f not in need and given:
                raise ValueError(f"{self.action}에는 {f}를 보내지 않습니다.")
        return self

    def to_json(self) -> dict[str, Any]:
        d: dict[str, Any] = {"task_id": self.task_id, "action": self.action}
        if self.new_est_minutes is not None:
            d["new_est_minutes"] = self.new_est_minutes
        if self.week_start is not None:
            d["week_start"] = self.week_start.isoformat()
        return d


class ProposalCreate(BaseModel):
    week_start: date | None = None  # 영향을 계산할 주. 생략 시 이번 주
    reason: str = Field(min_length=1)
    changes: list[ChangeIn] = Field(min_length=1)

    _monday = field_validator("week_start")(check_monday)


class Impact(BaseModel):
    current: LoadFigures
    after_proposal: LoadFigures


class ProposalOut(BaseModel):
    id: int
    status: str
    week_start: date
    base_plan_version: int
    reason: str
    changes: list[dict[str, Any]]
    impact: Impact


class ProposalDecision(BaseModel):
    id: int
    status: str


class ChangeLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proposal_id: int
    kind: str  # apply · revert
    task_id: int | None
    field: str
    before: Any
    after: Any
    created_at: UtcDatetime


class TaskTitle(BaseModel):
    id: int
    title: str


class ProposalHistoryItem(BaseModel):
    """GET /proposals 목록 항목. 조정안과 그 변경 이력을 함께 담는다."""

    id: int
    status: str
    week_start: date
    reason: str
    changes: list[dict[str, Any]]
    created_at: UtcDatetime
    decided_at: UtcDatetime | None  # 승인·거절 시각. pending이면 null. 되돌린 시각은 revert 이력의 created_at
    logs: list[ChangeLogOut]  # 승인(apply)·되돌리기(revert) 이력, 오래된 순
    tasks: list[TaskTitle]  # changes·logs가 가리키는 작업의 제목 (보관한 작업 포함)
    can_revert: bool  # 지금 POST /proposals/{id}/revert가 성공하는지. approved이고 승인 후 계획이 그대로이며 바꾼 작업을 보관하지 않았을 때만 true
