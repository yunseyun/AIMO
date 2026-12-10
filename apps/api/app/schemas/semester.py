from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SemesterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def _end_not_before_start(self):
        if self.end_date < self.start_date:
            raise ValueError("종료일은 시작일과 같거나 늦어야 합니다.")
        return self


class SemesterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    start_date: date
    end_date: date


class SemesterUpdate(BaseModel):
    """PATCH /semesters/{id}. 보낸 필드만 수정한다. 기간 검증은 기존 값과 합친 뒤 서비스에서 한다."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default=None, min_length=1, max_length=100)
    start_date: date = None
    end_date: date = None

    @field_validator("name", "start_date", "end_date", mode="before")
    @classmethod
    def _no_null(cls, v):
        if v is None:
            raise ValueError("null로 비울 수 없는 필드입니다.")
        return v
