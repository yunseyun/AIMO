from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.semester import SemesterOut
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


class WeekMetrics(BaseModel):
    week_start: date
    metrics: ReviewMetrics


class CompletionCount(BaseModel):
    total: int  # 보관하지 않은 항목 수
    completed: int  # 달성 확인(status = done)한 수


class SemesterReviewOut(BaseModel):
    """GET /reviews/semester. 저장하지 않고 조회할 때 기록으로 계산한다."""

    semester: SemesterOut
    counted_until: date | None  # 집계 마지막 날 = min(오늘, 종료일). 학기 시작 전이면 null
    metrics: ReviewMetrics  # 학기 전체: 작업별 학기 중 최신 기록 기준
    goals: CompletionCount
    milestones: CompletionCount
    weekly: list[WeekMetrics]  # 학기 첫 주부터 counted_until이 속한 주까지, 기록 없는 주는 0
    references: list[dict[str, Any]]
