"""명시적 단일 재계획 요청 및 보수적인 조정 후보 선택 (Mock/Real 공통)."""
from dataclasses import dataclass
from datetime import date, timedelta
import re
from typing import Literal, Iterable

from app.agents.chat_availability import explicit_availability
from app.agents.task_chat import parse_task_turn, TaskReport


@dataclass(frozen=True)
class AvailabilityIntent:
    week: date
    minutes: int | None  # None은 확인된 기존 값의 절반 요청


@dataclass(frozen=True)
class ChangeIntent:
    target: str
    kind: Literal['postpone', 'set_minutes']
    minutes: int | None = None


@dataclass(frozen=True)
class RefreshIntent:
    use_previous_week: bool = True


@dataclass(frozen=True)
class ClarifyIntent:
    pass


AUTO_REASON = '가용 시간 기준 조정: '


def parse_replan_turn(message: str, today: date):
    text = message.strip()
    if any(ch in text for ch in ('\n', '\r', '?', ';')):
        return None
    explicit = explicit_availability(text, today)
    if explicit is not None:
        return AvailabilityIntent(*explicit)
    text = text.rstrip('.!。 ')
    week_match = re.fullmatch(r'(이번\s*주|다음\s*주)(?:엔|는|에)?\s*(?:팀플\s*때문에\s*|알바\s*때문에\s*|시험\s*때문에\s*)?(\d{1,5})\s*(시간|분)\s*(?:밖에\s*못\s*써(?:요)?|밖에\s*없어(?:요)?)', text)
    half = re.fullmatch(r'(이번\s*주|다음\s*주)(?:엔|는|에)?\s*(?:팀플\s*때문에\s*|알바\s*때문에\s*|시험\s*때문에\s*)?(?:가용\s*)?시간(?:이|은)?\s*(?:반|절반)으로\s*줄었어(?:요)?', text)
    if week_match or half:
        match = week_match or half
        monday = today - timedelta(days=today.weekday())
        week = monday + timedelta(days=7 if match[1].replace(' ', '') == '다음주' else 0)
        if half:
            return AvailabilityIntent(week, None)
        minutes = int(match[2]) * (60 if match[3] == '시간' else 1)
        return AvailabilityIntent(week, minutes) if minutes <= 10080 else ClarifyIntent()
    if text in ('바뀐 계획으로 다시 조정해 줘', '바뀐 계획으로 다시 조정해줘', '계획 다시 조정해줘', '계획 다시 조정해 줘'):
        return RefreshIntent()
    if text in ('이번 주 계획 조정해줘', '이번 주 계획 조정해 줘', '계획 바꿔줘', '계획 바꿔 줘'):
        return RefreshIntent(False)
    task = parse_task_turn(message, today)
    if isinstance(task, TaskReport) and task.kind == 'postpone_request':
        # '미뤘어'는 이미 한 행동의 보고이므로 명시적인 재계획 요청과 구분한다.
        if '미뤘어' in text:
            return ClarifyIntent()
        return ChangeIntent(task.target, 'postpone')
    estimate = re.fullmatch(r'(.+?)\s+예상\s*시간(?:을|은)?\s*(\d{1,5})\s*(시간|분)(?:으?로)?\s*(?:바꿔\s*줘(?:요)?|변경해\s*줘(?:요)?|바꿔\s*주세요)', text)
    if estimate:
        target, amount, unit = estimate.groups()
        if re.search(r'그리고|말고|만약|하지만|안\s|못\s', target):
            return ClarifyIntent()
        minutes = int(amount) * (60 if unit == '시간' else 1)
        return ChangeIntent(target, 'set_minutes', minutes) if 0 < minutes <= 10080 else ClarifyIntent()
    # 복합 보고나 모호한 시간 변경을 목표 추출/자유 도구 경로로 넘기지 않는다.
    if re.search(r'이번\s*주|다음\s*주|가용\s*시간', text) and re.search(r'시간.*(?:줄|없|못\s*써|바꿔|변경)|가용\s*시간\s*(?:[:：]|은|는)?\s*\d', text):
        return ClarifyIntent()
    return None


@dataclass(frozen=True)
class ReplanCandidate:
    task_id: int
    est_minutes: int
    status: str
    progress_percent: int


def choose_postponements(candidates: Iterable[ReplanCandidate], *, available: int, remaining: int) -> list[int]:
    """미착수 작업만 대상으로 실제 가용 시간 초과 해소. 부분 진행/마감/예상 시간은 임의 변경하지 않는다.

    적은 작업 수를 보류하도록 큰 작업부터 고려하고 동률이면 ID로 결정한다.
    부분 작업을 보류해야만 해소되는 경우 자동 조정안 대신 확인을 요청한다.
    """
    if remaining <= available:
        return []
    eligible = sorted((c for c in candidates if c.status == 'todo' and c.progress_percent == 0 and c.est_minutes > 0),
                      key=lambda c: (-c.est_minutes, c.task_id))
    chosen = []
    for c in eligible:
        chosen.append(c.task_id)
        remaining -= c.est_minutes
        if remaining <= available:
            return chosen
    return []
