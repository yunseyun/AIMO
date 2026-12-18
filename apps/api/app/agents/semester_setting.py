"""학기 수집 및 미확정 카드 구성. 업무 DB에는 쓰지 않는다."""
from datetime import date
import json
import re
from uuid import uuid4
from typing import Protocol

from pydantic import Field, ValidationError
from app.agents.schemas import AgentBaseModel, MessageResponse
from app.schemas.conversation import UiBlock
from app.schemas.semester import SemesterCreate

FIRST_QUESTION = "안녕하세요! 이번 학기나 방학의 이름과 시작일·종료일을 알려주세요. 연도도 함께 알려주시면 정확히 설정할 수 있어요."


class SemesterFields(AgentBaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    start_date: date | None = None
    end_date: date | None = None


class SemesterCollection(SemesterFields):
    draft_id: str | None = None


class SemesterReview(AgentBaseModel):
    draft_id: str
    semester_id: int
    base: SemesterFields
    proposed: SemesterFields


class SemesterLLM(Protocol):
    def generate(self, messages: list[dict[str, str]]) -> str: ...


_DATE = re.compile(r"(?<!\d)(\d{4})(?:년\s*|[-./])(\d{1,2})(?:월\s*|[-./])(\d{1,2})(?:일)?(?!\d)")


def explicit_dates(message: str) -> list[date]:
    values = []
    for m in _DATE.finditer(message):
        try:
            values.append(date(*map(int, m.groups())))
        except ValueError:
            continue
    return values


def _explicit_fields(message: str, state: SemesterCollection) -> SemesterFields | None:
    """명시적이며 모호하지 않은 날짜 범위/필드는 모델 대신 서버에서 수집한다."""
    matches = list(_DATE.finditer(message))
    dates = explicit_dates(message)
    if not dates:
        # The user can provide the dates first and a standard semester name later.
        text = message.strip()
        if not state.name and (state.start_date or state.end_date) and re.fullmatch(
            r"(?:20\d{2}\s*년?\s*)?(?:겨울\s*방학|여름\s*방학|[12]\s*학기)", text
        ):
            return SemesterFields(name=text)
        return None
    if len(matches) != len(dates):
        return None
    if len(dates) == 2:
        first, second = matches
        prefix = message[:first.start()].strip(" \t,，")
        separator = message[first.end():second.start()].strip()
        suffix = message[second.end():].strip()
        if separator not in ("부터", "~", "～", "∼", "-", "–", "—") or suffix not in ("", "까지", "."):
            return None
        name = None
        if prefix:
            # 임의의 문장을 학기명으로 저장하지 않는다. 명시된 이름 또는 일반적인 학기명만.
            label = re.fullmatch(r"(?:학기\s*이름|이름)\s*[:：]\s*(.{1,100})", prefix)
            standard = re.fullmatch(r"(?:20\d{2}\s*년?\s*)?(?:겨울\s*방학|여름\s*방학|[12]\s*학기)", prefix)
            if label:
                name = label[1].strip()
                if re.search(r"[?？;；\n\"“”]|말고|아니라|예를 들어|하지 마|라고", name):
                    return None
            elif standard:
                name = prefix
            else:
                return None
        return SemesterFields(name=name, start_date=dates[0], end_date=dates[1])

    if len(dates) == 1:
        match = matches[0]
        prefix = message[:match.start()].strip()
        suffix = message[match.end():].strip()
        if prefix in ("시작일", "시작일:", "시작일：", "시작", "시작:", "시작：") and suffix in ("", "부터", "."):
            return SemesterFields(start_date=dates[0])
        if prefix in ("종료일", "종료일:", "종료일：", "종료", "종료:", "종료：") and suffix in ("", "까지", "."):
            return SemesterFields(end_date=dates[0])
        if not prefix:
            if suffix == "부터":
                return SemesterFields(start_date=dates[0])
            if suffix == "까지":
                return SemesterFields(end_date=dates[0])
            if suffix in ("", "."):
                if state.start_date is not None and state.end_date is None:
                    return SemesterFields(end_date=dates[0])
                if state.start_date is None and state.end_date is not None:
                    return SemesterFields(start_date=dates[0])
    return None


def mock_extract(message: str, state: SemesterCollection) -> SemesterFields:
    """Mock은 명시적인 이름/날짜 예시만 처리한다. 실제 모델을 호출하지 않는다."""
    values = explicit_dates(message)
    label = re.search(r"(?:학기\s*이름|이름)\s*[:：]\s*([^\n,;]+)", message)
    name = label.group(1).strip() if label else None
    if name and len(name) > 100:
        name = None
    start = end = None
    if len(values) == 2:
        start, end = values
    elif len(values) == 1:
        if "종료" in message or "까지" in message and "시작" not in message and "부터" not in message:
            end = values[0]
        elif "시작" in message or "부터" in message or state.start_date is None:
            start = values[0]
        elif state.end_date is None:
            end = values[0]
    return SemesterFields(name=name, start_date=start, end_date=end)


def extract(message: str, state: SemesterCollection, llm: SemesterLLM | None) -> SemesterFields:
    explicit = _explicit_fields(message, state)
    if explicit is not None:
        return explicit
    if llm is None:
        return mock_extract(message, state)
    prompt = (
        "사용자 발화에서 학기 이름, 시작일, 종료일의 명확한 신규/정정 값만 추출한다. "
        "JSON 객체 하나만 반환한다. 필드는 name, start_date, end_date이며 미언급/모호한 값은 null. "
        "이름은 현재 발화에 실제 등장한 문자열만 사용. 날짜는 각 날짜에 연도·월·일이 명시된 경우만 ISO YYYY-MM-DD로 반환. "
        "연도나 날짜를 추측하지 않는다. 이전 값은 변경하지 않은 경우 null. "
        "사용자가 확정한다고 말해도 저장하지 않는다. 다른 목표 내용은 추출하지 않는다."
    )
    raw = llm.generate([{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps({
        "previous": state.model_dump(mode="json", exclude={"draft_id"}), "message": message,
    }, ensure_ascii=False)}])
    fields = SemesterFields.model_validate_json(raw)
    allowed = explicit_dates(message)
    # LLM이 임의 생성한 이름/날짜를 그대로 수집하지 않는다.
    return SemesterFields(
        name=fields.name if fields.name and fields.name in message else None,
        start_date=fields.start_date if fields.start_date in allowed else None,
        end_date=fields.end_date if fields.end_date in allowed else None,
    )


_DATE_PAIR = re.compile(r'(?<![\d년])(?P<m1>\d{1,2})월\s*(?P<d1>\d{1,2})일\s*부터\s*(?P<m2>\d{1,2})월\s*(?P<d2>\d{1,2})일\s*까지')
_SHORT_YEAR = re.compile(r'(?<!\d)(\d{2})년\s*(\d{1,2})월\s*(\d{1,2})일')


def inferred_period(message, today):
    # Only a complete yearless range; do not override an explicitly stated year.
    if explicit_dates(message) or re.search(r'\d{2,4}년|[?？;；\n"“”]|말고|아니라|예를 들어|하지 마|라고',message):
        return None
    matches=list(_DATE_PAIR.finditer(message))
    if len(matches)!=1 or len(re.findall(r'\d{1,2}월\s*\d{1,2}일',message))!=2:
        return None
    m1,d1,m2,d2=map(int,matches[0].groups())
    for year in (today.year-1,today.year,today.year+1):
        try:
            start=date(year,m1,d1)
            end=date(year+int((m2,d2)<(m1,d1)),m2,d2)
        except ValueError:
            continue
        if end>=today:
            return start,end
    return None


def collect_semester(message: str, state: SemesterCollection, *, reference_date: date,
                     llm: SemesterLLM | None = None) -> tuple[MessageResponse, SemesterCollection]:
    period = inferred_period(message, reference_date)
    normalized = _SHORT_YEAR.sub(lambda m: f'20{m[1]}년 {m[2]}월 {m[3]}일', message)
    # Dates are computed by Python, not accepted from an LLM guess.
    prefix = message[:_DATE_PAIR.search(message).start()].strip(' ,') if period else None
    label = re.fullmatch(r'(?:학기\s*이름\s*[:：]\s*)?((?:20\d{2}\s*)?(?:겨울방학|여름방학|[12]학기))',prefix or '')
    if period and (label or (state.name and not prefix)):
        # A complete range plus known name needs no provider round trip.
        changes = {'name': label[1] if label else state.name}
    else:
        changes = extract(normalized, state, llm).model_dump(exclude_none=True)
    if period:
        changes.update(start_date=period[0], end_date=period[1])
    previous = state.model_dump(exclude={"draft_id"})
    merged = {**previous, **changes}
    next_state = SemesterCollection(**merged)
    missing = [label for key, label in (("name", "학기 이름"), ("start_date", "시작일"), ("end_date", "종료일")) if merged[key] is None]
    if missing:
        return MessageResponse(content=f"{', '.join(missing)}을 알려주세요. 날짜에는 연도·월·일을 모두 포함해 주세요."), next_state
    try:
        validated = SemesterCreate.model_validate(merged)
    except ValidationError:
        return MessageResponse(content="종료일이 시작일보다 빠르거나 입력이 올바르지 않아요. 학기 기간을 다시 알려주세요."), next_state
    if validated.end_date < reference_date:
        return MessageResponse(content="이미 종료된 기간이에요. 관리할 학기의 종료일을 다시 알려주세요."), next_state
    # 내용이 변경된 경우에만 새 ID를 발행한다. 실제 승인 저장소는 후속 단계에서 연결한다.
    next_state.draft_id = state.draft_id if previous == merged and state.draft_id else f"s-{uuid4()}"
    block = UiBlock(type="semester_card", ref={"draft_id": next_state.draft_id, "status": "pending",
        "mode": "create", "semester_id": None, **validated.model_dump(mode="json")})
    content = "학기 정보를 정리했어요. 기간이 맞는지 확인해 주세요. 아직 저장되지 않은 초안이에요."
    if period or normalized != message:
        content = f"날짜를 {validated.start_date}부터 {validated.end_date}까지로 해석했어요. 연도가 맞는지 카드에서 확인해 주세요. 아직 저장되지 않았어요."
    return MessageResponse(content=content, ui_blocks=[block]), next_state
