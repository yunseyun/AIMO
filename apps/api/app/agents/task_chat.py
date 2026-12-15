"""보수적인 채팅 작업 의도 해석. LLM의 자유 텍스트로는 쓰기를 허용하지 않는다.

지원하는 단일 작업 보고만 해석한다. 작업 ID/제목의 소유권·유일성 검증은 B1.
미루기는 조정안 승인 경로에 맡긴다. 실제 시간/사유/날짜는 추측하지 않는다.
"""
from dataclasses import dataclass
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
    kind: Literal['done', 'partial', 'skipped', 'postpone_request', 'clarify_percent']
    percent: int | None = None

    def progress(self) -> ProgressIn:
        if self.kind not in ('done', 'partial', 'skipped'):
            raise ValueError('직접 기록할 수 없는 요청입니다.')
        return ProgressIn(status=self.kind, percent=self.percent)


_QUERY = re.compile(r'(?:(이번\s*주|다음\s*주|오늘)\s*)?(?:할\s*일|작업)(?:을|를)?\s*(?:알려\s*줘(?:요)?|알려\s*주세요|보여\s*줘(?:요)?|보여\s*주세요|추천해\s*줘(?:요)?|추천해\s*주세요)')
_TODAY = re.compile(r'(오늘|이번\s*주|다음\s*주)\s*(?:뭐|무엇)(?:부터|를)?\s*(?:해야\s*해(?:요)?|하면\s*돼(?:요)?|할까(?:요)?)')
# 길이가 긴 표현부터 확인한다. 제목과 보고 사이의 공백은 필수다.
_REPORTS = (
    (r'(?:미뤄\s*줘(?:요)?|미뤄\s*주세요|미룰래(?:요)?|미뤘어(?:요)?|미루고\s*싶어(?:요)?)', 'postpone_request'),
    (r'(?:건너뛸래(?:요)?|건너뛰었어(?:요)?|건너뛰기로\s*했어(?:요)?)', 'skipped'),
    (r'(?:거의\s*다|조금|일부|부분\s*완료)\s*했어(?:요)?', 'clarify_percent'),
    (r'(?:절반(?:을)?\s*(?:정도\s*)?했어(?:요)?|반(?:을)?\s*했어(?:요)?)', 'partial'),
    (r'(?:끝냈어(?:요)?|완료했어(?:요)?|다\s*했어(?:요)?|완료했습니다)', 'done'),
)
# 부정/조건/질문/복합 지시는 직접 기록 대상으로 해석하지 않는다.
_UNSAFE_TARGET = re.compile(r'(?:^|\s)(?:안|못|아직|만약|혹시|않|그냥|아니|말고)(?:\s|$)|[?!\n\r;]|(?:그리고|하지만|인데|다면|라고|다면|할\s*거)')


def parse_task_turn(message: str, today: date) -> TaskQuery | TaskReport | None:
    text = message.strip()
    # 물음표는 조회에는 허용하지만 완료 보고에는 허용하지 않는다.
    q = text.rstrip('?.!。 ')
    match = _QUERY.fullmatch(q) or _TODAY.fullmatch(q)
    if match:
        when = (match[1] or '').replace(' ', '')
        monday = today - timedelta(days=today.weekday())
        return TaskQuery(monday + timedelta(days=7 if when == '다음주' else 0),
                         recommend=when == '오늘' or bool(_TODAY.fullmatch(q)) or '추천' in q)
    if '?' in text or '\n' in text or '\r' in text or re.match(r'^(?:목표|완료 기준|기한|학기 이름)\s*[:：]', text):
        return None
    text = text.rstrip('.!。 ')
    numeric = re.fullmatch(r'(?:(.+?)\s+)?([0-9]{1,3})\s*%\s*(?:정도\s*)?했어(?:요)?', text)
    if numeric:
        target, percent = numeric[1] or '', int(numeric[2])
        if _UNSAFE_TARGET.search(target):
            return None
        if percent == 100 and '정도' not in text:
            # 100%도 완료를 의미하지만 사용자가 명시한 수치만 적용한다.
            return TaskReport(target, 'done')
        if not 1 <= percent <= 99:
            return TaskReport(target, 'clarify_percent')
        return TaskReport(target, 'partial', percent)
    for suffix, kind in _REPORTS:
        match = re.fullmatch(r'(?:(.+?)\s+)?' + suffix, text)
        if match:
            target = match[1] or ''
            if _UNSAFE_TARGET.search(target):
                return None
            return TaskReport(target, kind, 50 if kind == 'partial' else None)
    return None


def normalized_target(text: str) -> str:
    return ' '.join(text.strip().split())


def task_ref(blocks: list[dict]) -> int | None:
    """직전 응답이 단일 작업 카드만 표시했을 때만 대명사를 해석한다."""
    if len(blocks) != 1 or blocks[0].get('type') != 'task_card':
        return None
    ref = blocks[0].get('ref', {})
    value = ref.get('task_id') if isinstance(ref, dict) else None
    return value if type(value) is int and value > 0 else None


def task_block(task_id: int) -> UiBlock:
    return UiBlock(type='task_card', ref={'task_id': task_id})
