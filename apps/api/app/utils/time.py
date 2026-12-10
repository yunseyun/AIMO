from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")


def today_kst() -> date:
    """'오늘'은 한국 날짜 기준 (S-03 4번)."""
    return datetime.now(KST).date()


def this_monday_kst() -> date:
    """이번 주 월요일 (한국 날짜 기준). week_start 생략 시 기본값."""
    today = today_kst()
    return today - timedelta(days=today.weekday())
