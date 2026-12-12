from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    content: str
    scope: str | None
    source: str
    evidence: list[dict[str, Any]]
    sample_size: int | None
    status: str
    last_confirmed_at: datetime | None


class MemoryUpdate(BaseModel):
    """PATCH /memories/{id}. 보낸 필드만 수정한다. kind는 바꿀 수 없다."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(default=None, min_length=1)
    scope: str | None = Field(default=None, max_length=200)  # null = 범위 비우기
    status: Literal["active", "off"] = None

    @field_validator("content", "status", mode="before")
    @classmethod
    def _no_null(cls, v):
        if v is None:
            raise ValueError("null로 비울 수 없는 필드입니다.")
        return v


class MemoryCreate(BaseModel):
    """B2가 서비스 함수로 저장할 때 쓰는 입력 (HTTP 경로 없음)."""

    kind: Literal["stated", "inferred"]
    content: str = Field(min_length=1)
    scope: str | None = Field(default=None, max_length=200)
    source: str = Field(min_length=1, max_length=50)
    evidence: list[dict[str, Any]] = []
    sample_size: int | None = Field(default=None, ge=0)
