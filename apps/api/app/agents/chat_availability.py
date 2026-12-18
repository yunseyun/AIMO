"""주차와 시간이 명시된 사용자 진술만 즉시 기록하는 보수적인 파서."""
import re
from datetime import date, timedelta


def explicit_availability(message: str, today: date) -> tuple[date, int] | None:
    # 한 목표에 필요한 시간과 사용자 전체 가용 시간을 혼동하지 않는다.
    match = re.fullmatch(r"(이번 주|다음 주|\d{4}-\d{2}-\d{2})\s*가용\s*시간\s*(?:은|는|[:：])?\s*(?:(\d{1,5})\s*시간(?:\s*(\d{1,2})\s*분)?|(\d{1,5})\s*분)(?:이야|이에요|입니다)?[.!]?", message.strip())
    if not match:
        return None
    when, hours, extra, minutes_only = match.groups()
    monday = today - timedelta(days=today.weekday())
    try:
        week = monday if when == "이번 주" else monday + timedelta(days=7) if when == "다음 주" else date.fromisoformat(when)
    except ValueError:
        return None
    if extra is not None and int(extra) >= 60:
        return None
    minutes = int(hours or 0) * 60 + int(extra or minutes_only or 0)
    if week.weekday() != 0 or week > date.max - timedelta(days=6) or minutes > 7 * 24 * 60:
        return None
    return week, minutes
