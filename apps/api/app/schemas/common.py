from datetime import UTC, datetime
from typing import Annotated

from pydantic import PlainSerializer


def _utc_iso(v: datetime) -> str:
    """발생 시각은 UTC ISO 8601(`...Z`)로 반환한다 (api-spec 공통). SQLite는 시간대를 저장하지 않아 UTC로 간주한다."""
    v = v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)
    return v.isoformat().replace("+00:00", "Z")


UtcDatetime = Annotated[datetime, PlainSerializer(_utc_iso, return_type=str)]
