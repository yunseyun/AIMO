from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.task import check_monday


class AvailabilityPatternIn(BaseModel):
    weekday_minutes: int = Field(ge=0)
    weekend_minutes: int = Field(ge=0)


class AvailabilityPatternOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weekday_minutes: int
    weekend_minutes: int


class AvailabilityIn(BaseModel):
    """PUT /availability. 직접 입력(user)·대화(chat)만 받는다."""

    week_start: date | None = None  # 생략 시 이번 주 월요일
    available_minutes: int = Field(ge=0)
    source: Literal["user", "chat"]

    _monday = field_validator("week_start")(check_monday)


class AvailabilityOut(BaseModel):
    week_start: date
    # 실행 취소로 그 주의 값이 사라지고 제안값도 만들 수 없으면 null
    available_minutes: int | None
    source: str | None
    confirmed: bool | None


LoadStatus = Literal["within", "using_buffer", "needs_adjustment"]


class LoadFigures(BaseModel):
    """부하 계산 결과. 가용 시간을 알 수 없으면(첫 사용) remaining_minutes 외에는 null."""

    available_minutes: int | None
    usable_minutes: int | None
    remaining_minutes: int
    overload_minutes: int | None
    over_available_minutes: int | None
    load_status: LoadStatus | None
    feasible: bool | None


class LoadOut(LoadFigures):
    availability_source: str | None
    availability_confirmed: bool | None
