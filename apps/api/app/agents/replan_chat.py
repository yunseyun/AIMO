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
    minutes: int | None  # None은 상대 변경 확인 요청 (즉시 저장하지 않음)
    reduction_minutes: int | None = None


@dataclass(frozen=True)
class ChangeIntent:
    target: str
    kind: Literal['postpone', 'set_minutes', 'assign_week']
    minutes: int | None = None
    week: date | None = None


@dataclass(frozen=True)
class RefreshIntent:
    use_previous_week: bool = True
    week: date | None = None


@dataclass(frozen=True)
class AlternativeIntent:
    pass


@dataclass(frozen=True)
class ClarifyIntent:
    decision: bool = False
    hold: bool = False


AUTO_REASON = '가용 시간 기준 조정: '


def proposal_decision(message: str) -> str | None:
    if any(c in message for c in ('\n', '\r', '?', '？')):
        return None
    # 반드시 직전 카드와 대화 소유권을 서버에서 확인한 뒤 적용한다.
    text = ' '.join(message.strip().rstrip('.!。！ ').split())
    if text in ('그렇게 해줘', '그렇게 해 줘', '이대로 바꿔줘', '이대로 바꿔 줘', '조정안 승인해줘', '조정안 승인해 줘'):
        return 'approve'
    if text in ('그대로 둘게', '조정안 거절해줘', '조정안 거절해 줘'):
        return 'reject'
    return None


_UNSAFE = re.compile(r'[?？;；\n\r"“”‘’]|(?:^|\s)(?:만약|혹시|친구가|팀원이|아니|안)(?:\s|$)|(?:라고|말고|하지만|다른\s*사람|예를\s*들어)')



def parse_replan_turn(message: str, today: date):
    text = message.strip()
    # Negative approval is not approval or rejection. Keep it outside goal extraction.
    if re.fullmatch(r'조정안\s*(?:승인하지\s*마(?:세요)?|아직\s*승인하지\s*마(?:세요)?|승인\s*보류해\s*줘(?:요)?)[.!。！]?', text):
        return ClarifyIntent(hold=True)
    if _UNSAFE.search(text):
        return None
    explicit = explicit_availability(text, today)
    if explicit is not None:
        return AvailabilityIntent(*explicit)
    text = text.rstrip('.!。 ')
    week_match = re.fullmatch(r'(이번\s*주|다음\s*주)(?:에는|엔|는|에)?\s*(?:팀플\s*때문에\s*|알바\s*때문에\s*|시험\s*때문에\s*)?(\d{1,5})\s*(시간|분)\s*(?:밖에\s*못\s*써(?:요)?|밖에\s*없어(?:요)?|만\s*쓸\s*수\s*있어(?:요)?)(?:[.。]\s*계획(?:을)?\s*조정해\s*줘(?:요)?)?', text)
    half = re.fullmatch(r'(이번\s*주|다음\s*주)(?:에는|엔|는|에)?\s*(?:팀플\s*때문에\s*|알바\s*때문에\s*|시험\s*때문에\s*)?(?:가용\s*)?시간(?:이|은)?\s*(?:반|절반)으로\s*줄었어(?:요)?', text)
    reduction = re.fullmatch(r'(이번\s*주|다음\s*주)(?:에는|엔|는|에)?\s*(?:(?:팀플|알바|시험|과제|수업|회의)\s*때문에\s*)?(?:가용\s*)?시간(?:이|은)?\s*(\d{1,5})\s*(시간|분)(?:만큼)?\s*줄었어(?:요)?', text)
    if week_match or half or reduction:
        match = week_match or half or reduction
        monday = today - timedelta(days=today.weekday())
        week = monday + timedelta(days=7 if match[1].replace(' ', '') == '다음주' else 0)
        if half:
            return AvailabilityIntent(week, None)
        minutes = int(match[2]) * (60 if match[3] == '시간' else 1)
        if reduction:
            return AvailabilityIntent(week, None, minutes) if 0 < minutes <= 10080 else ClarifyIntent()
        return AvailabilityIntent(week, minutes) if minutes <= 10080 else ClarifyIntent()
    if text in ('다른 조정안 보여줘', '다른 조정안 보여 줘', '다른 조정안 추천해줘', '다른 조정안 추천해 줘'):
        return AlternativeIntent()
    # 명확한 주간 재검토 및 주 재배정. 날짜를 임의 보정하지 않는다.
    monday = today - timedelta(days=today.weekday())
    refresh = re.fullmatch(r'(이번\s*주|다음\s*주)\s*계획(?:을)?\s*(?:다시\s*)?조정해\s*줘(?:요)?', text)
    if refresh:
        return RefreshIntent(False, monday + timedelta(days=7)) if refresh[1].replace(' ', '') == '다음주' else RefreshIntent(False)
    assign = re.fullmatch(r'(.+?)\s+(이번\s*주|다음\s*주|\d{4}-\d{2}-\d{2})(?:\s*주)?(?:로|에)\s*(?:옮겨\s*줘(?:요)?|배정해\s*줘(?:요)?|미뤄\s*줘(?:요)?|옮겨\s*주세요)', text)
    if assign:
        target, when = assign.groups()
        if re.search(r'[.,，。]|그리고|(?:^|\s)못(?:\s|$)|목표\s*[:：]|완료\s*기준\s*[:：]', target):
            return ClarifyIntent()
        try:
            week = monday if when.replace(' ', '') == '이번주' else monday + timedelta(days=7) if when.replace(' ', '') == '다음주' else date.fromisoformat(when)
        except ValueError:
            return ClarifyIntent()
        if week.weekday() != 0 or week < monday or week > date.max - timedelta(days=6):
            return ClarifyIntent()
        return ChangeIntent(target, 'assign_week', week=week)
    if text in ('바뀐 계획으로 다시 조정해 줘', '바뀐 계획으로 다시 조정해줘', '계획 다시 조정해줘', '계획 다시 조정해 줘'):
        return RefreshIntent()
    if text in ('이번 주 계획 조정해줘', '이번 주 계획 조정해 줘', '계획 바꿔줘', '계획 바꿔 줘', '계획 조정해줘', '계획 조정해 줘', '계획 조정해 줘요', '계획을 조정해 줘'):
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
        if re.search(r'[.,，。]|그리고|말고|만약|하지만|안\s|못\s|목표\s*[:：]|완료\s*기준\s*[:：]', target):
            return ClarifyIntent()
        minutes = int(amount) * (60 if unit == '시간' else 1)
        return ChangeIntent(target, 'set_minutes', minutes) if 0 < minutes <= 10080 else ClarifyIntent()
    # 복합 보고나 모호한 시간 변경을 목표 추출/자유 도구 경로로 넘기지 않는다.
    if re.search(r'이번\s*주|다음\s*주|가용\s*시간', text) and re.search(r'시간.*(?:줄|없|부족|못\s*써|바꿔|변경|늘|빠듯)|가용\s*시간\s*(?:[:：]|은|는)?\s*\d', text):
        return ClarifyIntent()
    if re.search(r'(?:계획|일정|작업).*(?:재계획|조정해|재배정|옮겨|미뤄)', text):
        return ClarifyIntent()
    return None


@dataclass(frozen=True)
class ReplanCandidate:
    task_id: int
    est_minutes: int
    status: str
    progress_percent: int
    deadline: date | None = None
    prefer_keep: bool = False


def choose_postponements(candidates: Iterable[ReplanCandidate], *, available: int, remaining: int) -> list[int]:
    """미착수 작업만 대상으로 실제 가용 시간 초과 해소. 부분 진행/마감/예상 시간은 임의 변경하지 않는다.

    확정 마감이 늦거나 미정인 작업부터 고려하고 동률이면 큰 작업·ID 순으로 결정한다.
    마지막에 불필요한 보류를 제거한다.
    부분 작업을 보류해야만 해소되는 경우 자동 조정안 대신 확인을 요청한다.
    """
    if remaining <= available:
        return []
    eligible = sorted((c for c in candidates if c.status == 'todo' and c.progress_percent == 0 and c.est_minutes > 0),
                      key=lambda c: (-(c.deadline or date.max).toordinal(), c.prefer_keep, -c.est_minutes, c.task_id))
    excess = remaining - available
    chosen = []
    freed = 0
    for c in eligible:
        chosen.append(c)
        freed += c.est_minutes
        if freed >= excess:
            # 마감이 가까운 후보부터 제거할 수 있는지 확인한다.
            for candidate in reversed(chosen[:]):
                if freed - candidate.est_minutes >= excess:
                    chosen.remove(candidate)
                    freed -= candidate.est_minutes
            return [c.task_id for c in chosen]
    return []


def alternative_postponements(candidates: Iterable[ReplanCandidate], previous: tuple[int, ...], *,
                              available: int, remaining: int) -> list[list[int]]:
    """기존 추천과 적어도 한 작업이 다른 후보를 결정론적으로 탐색한다."""
    candidates = tuple(candidates)
    options = []
    for omit in previous:
        ids = choose_postponements((c for c in candidates if c.task_id != omit),
                                   available=available, remaining=remaining)
        if ids and set(ids) != set(previous) and ids not in options:
            options.append(ids)
    return options
