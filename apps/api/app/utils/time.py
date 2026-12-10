from datetime import date, datetime
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")


def today_kst() -> date:
    """'오늘'은 한국 날짜 기준 (S-03 4번)."""
    return datetime.now(KST).date()
