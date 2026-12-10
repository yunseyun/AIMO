from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.task import check_monday


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: date | None = None  # 회고할 주의 월요일. 생략 시 이번 주

    _monday = field_validator("week_start")(check_monday)


class ReviewPeriod(BaseModel):
    week_start: date
    week_end: date


class ReviewMetrics(BaseModel):
    """그 주에 실행한 날짜(performed_on)로 기록한 작업을 작업별 최신 기록 기준으로 센다."""

    completed_task_count: int
    partial_task_count: int
    postponed_task_count: int
    skipped_task_count: int
    completed_est_minutes: int  # 완료한 작업의 예상 분 합계


class ReviewOut(BaseModel):
    id: int
    period: ReviewPeriod
    metrics: ReviewMetrics
    narrative: str | None
    references: list[dict[str, Any]]


class NarrativeIn(BaseModel):
    """B2가 서비스 함수로 회고 문장을 저장할 때 쓰는 입력 (HTTP 경로 없음)."""

    narrative: str = Field(min_length=1)
