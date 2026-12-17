"""보수적인 채팅 작업 의도 해석. LLM의 자유 텍스트로는 쓰기를 허용하지 않는다.

명시적인 작업 보고와 제한된 부가 정보만 해석한다. 작업 ID/제목의 소유권·유일성 검증은 B1.
미루기는 조정안 승인 경로에 맡긴다. 실제 시간/사유/날짜는 추측하지 않는다.
"""
from dataclasses import dataclass, replace
from datetime import date, timedelta
import re
from typing import Literal

from app.schemas.conversation import UiBlock
from app.schemas.progress import ProgressIn


@dataclass(frozen=True)
class TaskQuery:
    week_start: date
    recommend: bool = False


@dataclass(frozen=True)
class TaskReport:
    target: str
    kind: Literal['done', 'partial', 'skipped', 'postpone_request', 'clarify_percent', 'observation']
    percent: int | None = None
    actual_minutes: int | None = None
    reason: str | None = None
    note: str | None = None
    performed_on: date | None = None

    def progress(self) -> ProgressIn:
        if self.kind not in ('done', 'partial', 'skipped'):
            raise ValueError('직접 기록할 수 없는 요청입니다.')
        return ProgressIn(status=self.kind, percent=self.percent, actual_minutes=self.actual_minutes,
                          reason=self.reason, note=self.note, performed_on=self.performed_on)


@dataclass(frozen=True)
class TaskClarification:
    suggestion: str | None = None


_QUERY = re.compile(r'(?:(이번\s*주|다음\s*주|오늘)\s*)?(?:할\s*일|작업)(?:을|를)?\s*(?:알려\s*줘(?:요)?|알려\s*주세요|보여\s*줘(?:요)?|보여\s*주세요|추천해\s*줘(?:요)?|추천해\s*주세요)')
_TODAY = re.compile(r'(오늘|이번\s*주|다음\s*주)\s*(?:뭐|무엇)(?:부터|를)?\s*(?:해야\s*해(?:요)?|하면\s*돼(?:요)?|할까(?:요)?)')
# 길이가 긴 표현부터 확인한다. 제목과 보고 사이의 공백은 필수다.
_REPORTS = (
    (r'(?:미뤄\s*줘(?:요)?|미뤄\s*주세요|미룰래(?:요)?|미뤘어(?:요)?|미루고\s*싶어(?:요)?)', 'postpone_request'),
    (r'(?:건너뛸래(?:요)?|건너뛰었어(?:요)?|건너뛰기로\s*했어(?:요)?)', 'skipped'),
    (r'(?:아직\s*안\s*끝났는데\s*)?(?:거의\s*다|조금|일부|부분\s*완료)\s*했어(?:요)?', 'clarify_percent'),
    (r'(?:절반(?:을)?\s*(?:정도\s*)?했어(?:요)?|반(?:을)?\s*했어(?:요)?)', 'partial'),
    (r'(?:끝냈어(?:요)?|완료했어(?:요)?|다\s*했어(?:요)?|완료했습니다|마쳤어(?:요)?|마무리했어(?:요)?)', 'done'),
    (r'(?:못\s*했어(?:요)?|하지\s*못했어(?:요)?|시작했어(?:요)?|진행\s*중이야|진행\s*중이에요)', 'observation'),
)
# 부정/조건/질문/복합 지시는 직접 기록 대상으로 해석하지 않는다.
_UNSAFE_TARGET = re.compile(r'(?:^|\s)(?:안|못|아직|만약|혹시|않|그냥|아니|말고)(?:\s|$)|[?!？！\n\r;.,，。"“”‘’]|(?:그리고|하지만|인데|다면|라고|할\s*거|했(?:고|지만)|끝냈(?:고|는데)|않았|아니라|예를\s*들어)')
_OTHER_OR_FUTURE = re.compile(r'^(?:내일|모레)\s|(?:^|\s)(?:친구가|팀원이|동료가|다른\s*사람이|누가)(?:\s|$)|(?:했다고|끝냈다고|완료했다고)')
_FIELD = re.compile(r'^(?:목표|완료\s*기준|기한|학기\s*이름|이름|시작일|종료일)\s*[:：]')
_FEEDBACK = r'(?:생각보다|예상보다)\s*(?:오래|시간이\s*많이|짧게)\s*걸렸어(?:요)?'
_TIME = re.compile(r'(?:(\d{1,4})\s*시간(?:\s*(\d{1,4})\s*분)?|(\d{1,5})\s*분)\s*(?:정도\s*)?걸렸어(?:요)?')
_DEICTIC = ('', '이거', '이걸', '이 작업', '이 작업을', '그거', '그걸', '그 작업', '그 작업을')


def _minutes(text: str) -> int | None:
    match = _TIME.fullmatch(text)
    if not match:
        return None
    minutes = int(match[1] or 0) * 60 + int(match[2] or match[3] or 0)
    # DB 정수 범위 및 명백한 오인 방지. 범위를 넘으면 확인부터 한다.
    return minutes if minutes <= 10080 else None


def _report(text: str) -> TaskReport | None:
    numeric = re.fullmatch(r'(?:(.+?)\s+)?([0-9]{1,3})\s*%\s*(?:정도\s*)?했어(?:요)?', text)
    if numeric:
        target, percent = numeric[1] or '', int(numeric[2])
        if _UNSAFE_TARGET.search(target):
            return None
        if percent == 100 and '정도' not in text:
            return TaskReport(target, 'done')
        if not 1 <= percent <= 99:
            return TaskReport(target, 'clarify_percent')
        return TaskReport(target, 'partial', percent)
    for suffix, kind in _REPORTS:
        bare = re.fullmatch(suffix, text)
        if bare:
            return TaskReport('', kind, 50 if kind == 'partial' else None,
                              note=text if kind == 'observation' else None)
        match = re.fullmatch(r'(.+?)\s+(' + suffix + ')', text)
        if match:
            target = match[1] or ''
            if _UNSAFE_TARGET.search(target):
                return None
            return TaskReport(target, kind, 50 if kind == 'partial' else None,
                              note=match[2] if kind == 'observation' else None)
    # 상태를 단정하지 않는 정성적 시간 피드백.
    if re.fullmatch(_FEEDBACK, text):
        return TaskReport('', 'observation', note=text)
    feedback = re.fullmatch(r'(.+?)\s+(' + _FEEDBACK + ')', text)
    if feedback and not _UNSAFE_TARGET.search(feedback[1] or ''):
        return TaskReport(feedback[1] or '', 'observation', note=feedback[2])
    # 단독 실제 시간은 직전 작업 카드 또는 명시적 대상에만 연결한다.
    bare_minutes = _minutes(text)
    if bare_minutes is not None:
        return TaskReport('', 'observation', actual_minutes=bare_minutes)
    duration = re.fullmatch(r'(.+?)\s+(' + _TIME.pattern + ')', text)
    if duration and not _UNSAFE_TARGET.search(duration[1] or ''):
        minutes = _minutes(duration[2])
        if minutes is not None:
            return TaskReport(duration[1] or '', 'observation', actual_minutes=minutes)
    return None


def parse_task_turn(message: str, today: date) -> TaskQuery | TaskReport | None:
    text = message.strip()
    q = text.rstrip('?.!。？！ ')
    match = _QUERY.fullmatch(q) or _TODAY.fullmatch(q)
    if match:
        when = (match[1] or '').replace(' ', '')
        monday = today - timedelta(days=today.weekday())
        return TaskQuery(monday + timedelta(days=7 if when == '다음주' else 0),
                         recommend=when == '오늘' or bool(_TODAY.fullmatch(q)) or '추천' in q)
    if any(c in text for c in '?？\n\r;"“”‘’') or _FIELD.match(text) or _OTHER_OR_FUTURE.search(text):
        return None
    text = text.rstrip('.!。！ ')
    performed_on = None
    day = re.match(r'^(오늘|어제|\d{4}-\d{2}-\d{2})(?:은|는|에)?\s+', text)
    if day:
        try:
            performed_on = (today if day[1] == '오늘' else today - timedelta(days=1)
                            if day[1] == '어제' else date.fromisoformat(day[1]))
        except ValueError:
            return None
        if performed_on > today:
            return None
        text = text[day.end():]
    # 보고 이후에 나온 제한된 부가 문장만 허용한다. 다른 작업/의도는 분리한다.
    parts = re.split(r'[.。]\s*|[,，]\s*', text)
    core = parts[0]
    reason = None
    # 사유가 명시된 단일 미수행 보고: "피곤해서 코딩 못 했어".
    cause = re.fullmatch(r'(.{1,200}?(?:때문에|해서|어서|여서))\s+(.+?\s+못\s*했어(?:요)?)', core)
    if cause and not _UNSAFE_TARGET.search(cause[1]):
        reason, core = cause.groups()
    report = _report(core)
    if report is None:
        return None
    report = replace(report, reason=reason, performed_on=performed_on)
    for extra in parts[1:]:
        minutes = _minutes(extra)
        if minutes is not None and report.actual_minutes is None:
            report = replace(report, actual_minutes=minutes)
        elif re.fullmatch(_FEEDBACK, extra) and report.note is None:
            report = replace(report, note=extra)
        elif (why := re.fullmatch(r'(?:사유|이유)\s*[:：]\s*(.{1,300})', extra)) and report.reason is None and not _UNSAFE_TARGET.search(why[1]):
            report = replace(report, reason=why[1])
        else:
            return None
    if report.kind == 'postpone_request' and (len(parts) > 1 or performed_on is not None):
        return None
    return report


def needs_progress_clarification(message: str) -> bool:
    """명시 문법 밖의 실행 보고 후보만 안전한 확인 경로로 보낸다."""
    text = message.strip()
    if _FIELD.match(text) or re.match(r'^(?:목표|학기)\b', text):
        return False
    if any(c in text for c in '?？"“”‘’'):
        return False
    return bool(re.search(r'끝냈|끝났|완료했|절반\s*했|거의\s*다\s*했|못\s*했|진행했|정리했|작성했|걸렸|건너뛰었|마쳤|마무리했', text))


def parse_progress_availability(message: str, today: date):
    """S-03 복합 발화: 하나의 명확한 실행 보고와 확정 가용 시간만 결합한다."""
    from app.agents.replan_chat import AvailabilityIntent, parse_replan_turn
    # '했고'는 두 명시적 절을 연결하는 경우만 분리한다.
    match = re.fullmatch(r'(.+?)\s*했고[,，]?\s+(.+)', message.strip())
    if match:
        left, right = match[1] + ' 했어', match[2]
    else:
        parts = re.split(r'[.。]\s+|[,，]\s+|\s+그리고\s+', message.strip(), maxsplit=1)
        if len(parts) != 2:
            return None
        left, right = parts
    report = parse_task_turn(left, today)
    availability = parse_replan_turn(right, today)
    if (isinstance(report, TaskReport) and report.kind in ('done', 'partial', 'skipped', 'observation')
            and isinstance(availability, AvailabilityIntent) and availability.minutes is not None):
        return report, availability
    return None


def normalized_target(text: str) -> str:
    return ' '.join(text.strip().split())


def is_deictic_target(target: str) -> bool:
    return target in _DEICTIC


def matches_title(target: str, title: str) -> bool:
    title = normalized_target(title)
    return target in (title, *(title + particle for particle in ('을', '를', '은', '는')))


def task_ref(blocks: list[dict]) -> int | None:
    """직전 응답이 단일 작업 카드만 표시했을 때만 대명사를 해석한다."""
    if len(blocks) != 1 or blocks[0].get('type') != 'task_card':
        return None
    ref = blocks[0].get('ref', {})
    value = ref.get('task_id') if isinstance(ref, dict) else None
    return value if type(value) is int and value > 0 else None


def task_block(task_id: int, event_id: int | None = None) -> UiBlock:
    ref = {'task_id': task_id}
    if event_id is not None:
        ref['progress_event_id'] = event_id
    return UiBlock(type='task_card', ref=ref)
