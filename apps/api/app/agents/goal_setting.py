"""목표 설정 AI 호출 및 구조화 응답 검증."""

from app import config
import logging
import re
from datetime import date
from typing import Protocol

from openai import APIError
from pydantic import TypeAdapter, ValidationError

from .errors import AgentErrorCode, get_error_message
from .goal_schemas import (
    GOAL_SETTING_RESPONSE_ADAPTER,
    GoalQuestionResponse,
    GoalClarificationResponse,
    GoalClarificationTurn,
    GoalSettingResponse,
    GoalSettingState,
)
from .goal_state import (
    GoalConversationContext, InvalidGoalStateTransition,
    advance_goal_context, validate_goal_transition,
)
from .llm_client import LLMError, get_client
from .prompts.goal_setting import build_goal_setting_messages
from .schemas import ErrorResponse, NonEmptyString


logger = logging.getLogger(__name__)


class GoalSettingLLM(Protocol):
    """목표 설정 전용 LLM 인터페이스."""

    def generate(self, messages: list[dict[str, str]]) -> str:
        ...


class InvalidGoalLLMResponse(ValueError):
    """모델 응답이 정상적인 목표 설정 결과가 아닌 경우."""


class BazeGoalSettingLLM:
    """실제 API 호출이 필요한 경우 명시적으로 주입하는 어댑터."""

    def generate(self, messages: list[dict[str, str]]) -> str:
        client = get_client()
        try:
            model = config.get_settings().openai_model.strip()
            if not model:
                raise LLMError("AI 모델 설정이 누락되었습니다.")
            response = client.responses.create(model=model, input=messages)
            if getattr(response, "status", None) != "completed":
                raise InvalidGoalLLMResponse("완료되지 않은 AI 응답입니다.")
            for item in getattr(response, "output", []) or []:
                if getattr(item, "type", None) == "function_call":
                    raise InvalidGoalLLMResponse("도구 호출은 허용되지 않습니다.")
                for part in getattr(item, "content", []) or []:
                    if getattr(part, "type", None) == "refusal":
                        raise InvalidGoalLLMResponse("목표 설정 응답이 거부되었습니다.")
            text = getattr(response, "output_text", None)
            if not isinstance(text, str) or not text.strip():
                raise InvalidGoalLLMResponse("AI 응답에 텍스트가 없습니다.")
            return text
        except APIError:
            raise LLMError("AI API 호출 중 문제가 발생했습니다.") from None
        finally:
            client.close()


def parse_goal_setting_response(raw_response: str) -> GoalSettingResponse:
    """JSON 문자열을 엄격하게 검증한다. 날짜는 JSON 날짜 문자열을 허용한다."""
    if not isinstance(raw_response, str) or not raw_response.strip():
        raise InvalidGoalLLMResponse("AI 응답에 텍스트가 없습니다.")
    return GOAL_SETTING_RESPONSE_ADAPTER.validate_json(raw_response)


def _error(code: AgentErrorCode) -> ErrorResponse:
    return ErrorResponse(code=code.value, message=get_error_message(code))


RETRY_INSTRUCTION = (
    "\n\n# 응답 형식 재검증\n"
    "직전 생성 결과가 검증을 통과하지 못했다. "
    "입력 데이터를 다시 검토하고 JSON Schema와 모든 검증 규칙에 맞는 "
    "JSON 객체 하나만 반환한다. Markdown이나 추가 설명은 넣지 않는다."
    " 모든 이전 후보 ID와 정보를 유지하고, 명시적 미정은 undecided로 표시한다."
    " 기존에 값이 있었던 변경 필드마다 실제 사용자 발화 인용을 corrections에 하나씩 넣는다."
    " 새로 채운 필드나 바뀌지 않은 필드에는 corrections를 넣지 않는다."
    " 모호한 목표 대상은 goal_clarification으로 확인하며 상태를 바꾸지 않는다."
    " 확인 대화 기록의 이전 발화는 대상이 밝혀지면 반영한다."
    " 초안은 drafts 배열과 pending 상태를 사용한다."
)



# 특정 목표나 다른 정보를 포함하지 않는, 짧고 명시적인 날짜 답변만 감지한다.
# 복잡한 날짜 표현, 복합 발화, 대상이 명시된 발화는 기존 LLM 경로에 맡긴다.
_BARE_DEADLINE = re.compile(
    r"(?P<label>(?:(?P<year>[0-9]{4})년\s*)?(?P<month>[0-9]{1,2})월\s*"
    r"(?P<day>[0-9]{1,2})일)\s*까지"
    r"(?:\s*(?:완료|달성|끝내|마무리)(?:하고|하|고)?\s*(?:싶어(?:요)?|할게(?:요)?|할래(?:요)?)?)?"
    r"[.!?。]*"
)


def bare_deadline_label(message: str) -> str | None:
    """보수적으로 인식한 날짜 문자열을 반환한다. 연도/목표를 추정하지 않는다."""
    match = _BARE_DEADLINE.fullmatch(message.strip())
    if match is None:
        return None
    try:
        date(int(match.group("year") or 2000), int(match.group("month")), int(match.group("day")))
    except ValueError:
        return None
    return match.group("label")


def deadline_target_question(state: GoalSettingState, label: str) -> str:
    """서버가 안전하게 구성하는 목표 선택 질문."""
    candidates = ", ".join(
        f"{index}번 ({candidate.title or '제목 미정'})"
        for index, candidate in enumerate(state.candidates, start=1)
    )
    return f"현재 목표 후보는 {candidates}예요. 어느 목표를 {label}까지 달성하고 싶으신가요?"


def build_deadline_clarification(
    message: str,
    state: GoalSettingState,
    previous_question: GoalQuestionResponse | GoalClarificationResponse | None,
) -> GoalClarificationResponse | None:
    """직전 질문과 다른 날짜 답변의 목표가 모호한 경우 상태를 보존한다."""
    if len(state.candidates) < 2 or not isinstance(previous_question, GoalQuestionResponse):
        return None
    if previous_question.field == "deadline":
        return None
    label = bare_deadline_label(message)
    if label is None:
        return None
    return GoalClarificationResponse(
        content=deadline_target_question(state, label),
        state=state.model_copy(deep=True),
    )


def resolve_deadline_clarification(
    message: str,
    state: GoalSettingState,
    previous_question: GoalQuestionResponse | GoalClarificationResponse | None,
    clarification_history: list[GoalClarificationTurn] | None,
    reference_date: date,
) -> GoalQuestionResponse | None:
    """단순 날짜 + 명확한 단일 목표 선택의 미입력 기한만 반영한다.

    날짜가 과거이거나 연도 해석이 추가로 필요하거나, 여러 후보가 일치하거나,
    기존 답변의 정정/복합 발화/선택 정보 판단이 필요한 경우는 LLM에 맡긴다.
    """
    if not isinstance(previous_question, GoalClarificationResponse) or len(state.candidates) < 2:
        return None
    if not clarification_history or len(clarification_history) != 1:
        return None
    earlier = clarification_history[0].user_message
    label = bare_deadline_label(earlier)
    if label is None or previous_question.content != deadline_target_question(state, label):
        return None
    match = _BARE_DEADLINE.fullmatch(earlier.strip())
    if match is None:
        return None
    try:
        deadline = date(int(match.group("year") or reference_date.year),
                        int(match.group("month")), int(match.group("day")))
    except ValueError:
        return None
    if deadline < reference_date:
        return None

    # 발화 전체가 목표 번호 또는 하나의 제목에만 일치하는 짧은 답변이어야 한다.
    choice = message.strip().rstrip(".!?。 ").strip()
    number = re.fullmatch(r"(?:목표\s*)?([1-9][0-9]*)번(?:\s*목표)?", choice)
    if number:
        # 지나치게 긴 숫자는 해석하지 않고 기존 경로에 맡긴다.
        if len(number.group(1)) > len(str(len(state.candidates))):
            return None
        index = int(number.group(1)) - 1
        if not 0 <= index < len(state.candidates):
            return None
    else:
        normalized = " ".join(choice.casefold().split())
        if len(normalized) < 2:
            return None
        matches = [i for i, candidate in enumerate(state.candidates)
                   if candidate.title and f" {normalized} " in f" {' '.join(candidate.title.casefold().split())} "]
        if len(matches) != 1:
            return None
        index = matches[0]

    old = state.candidates[index]
    if old.deadline_status != "unanswered":
        return None  # 기존 응답을 변경하는 경우에는 기존 정정 검증 경로를 사용한다.
    updated = state.model_copy(deep=True)
    updated.candidates[index] = type(old).model_validate({
        **old.model_dump(), "deadline": deadline, "deadline_status": "specified",
    })
    # 선택된 후보부터 부족한 필수 정보를 확인한다. 모두 준비된 경우에는
    # 선택 정보 필요 여부를 판단할 수 있도록 일반 목표 설정 경로에 맡긴다.
    order = [index] + [i for i in range(len(updated.candidates)) if i != index]
    questions = {
        "title": "어떤 목표를 이루고 싶어요?",
        "completion_criteria": "어떤 결과물이 있으면 목표를 달성했다고 판단할 수 있을까요?",
        "deadline": "언제까지 달성하고 싶어요? 아직 미정이라면 그렇게 알려 주세요.",
    }
    for i in order:
        candidate = updated.candidates[i]
        missing = candidate.required_missing_fields()
        if missing:
            field = missing[0]
            return GoalQuestionResponse(
                content=f"목표 {i + 1}번: {questions[field]}",
                state=updated, candidate_id=candidate.candidate_id, field=field,
            )
    return None


class GoalSettingService:
    """한 번의 목표 설정 대화를 처리한다. 상태 저장 및 승인은 담당하지 않는다."""

    def __init__(self, llm: GoalSettingLLM):
        self.llm = llm
        self.semester_context = None

    def run(
        self,
        message: str,
        state: GoalSettingState,
        *,
        reference_date: date,
        previous_question: GoalQuestionResponse | GoalClarificationResponse | None = None,
        clarification_history: list[GoalClarificationTurn] | None = None,
    ) -> GoalSettingResponse | ErrorResponse:
        try:
            message = TypeAdapter(NonEmptyString).validate_python(message)
        except ValidationError:
            return _error(AgentErrorCode.INVALID_MESSAGE)

        # 상태 및 날짜는 서버 호출자가 관리한다. 잘못된 맥락은 모델에 전달하지 않는다.
        try:
            messages = build_goal_setting_messages(
                message, state, reference_date=reference_date,
                previous_question=previous_question,
                clarification_history=clarification_history,
                semester_context=self.semester_context,
            )
        except (TypeError, ValueError):
            return _error(AgentErrorCode.INVALID_USER_CONTEXT)

        # 형식이 유효해도 이미 제공한 날짜를 다시 질문하는 오류를 막는다.
        # 대상이 없는 짧은 날짜 답변에 한정하며 기존 상태 검증은 유지한다.
        clarification = build_deadline_clarification(message, state, previous_question)
        if clarification is not None:
            logger.debug("goal_clarification reason=ambiguous_deadline_target")
            return clarification
        resolved = resolve_deadline_clarification(
            message, state, previous_question, clarification_history, reference_date,
        )
        if resolved is not None:
            validate_goal_transition(state, resolved, message=message,
                                     clarification_history=clarification_history)
            logger.debug("goal_clarification reason=deadline_target_resolved")
            return resolved

        for attempt in range(2):
            request_messages = [dict(item) for item in messages]
            if attempt:
                request_messages[0]["content"] += RETRY_INSTRUCTION
            try:
                raw_response = self.llm.generate(request_messages)
                response = parse_goal_setting_response(raw_response)
                validate_goal_transition(
                    state, response, message=message,
                    clarification_history=clarification_history,
                )
                return response
            except (ValidationError, InvalidGoalLLMResponse, InvalidGoalStateTransition) as error:
                # 진단 로그에 사용자 발화/원본 응답/검증 입력값을 넣지 않는다.
                if isinstance(error, ValidationError):
                    reason = ",".join(sorted({item["type"] for item in error.errors(include_input=False, include_context=False, include_url=False)}))
                else:
                    # 현재 두 예외는 코드에 정의된 고정 오류 문구만 사용한다.
                    reason = str(error) if isinstance(error, InvalidGoalStateTransition) else "invalid_api_output"
                logger.debug("goal_validation attempt=%s error=%s reason=%s", attempt + 1, type(error).__name__, reason)
                if attempt == 1:
                    return _error(AgentErrorCode.INVALID_LLM_RESPONSE)
            except (LLMError, APIError):
                return _error(AgentErrorCode.LLM_REQUEST_ERROR)

        return _error(AgentErrorCode.INVALID_LLM_RESPONSE)

    def run_turn(
        self,
        message: str,
        context: GoalConversationContext,
        *,
        reference_date: date,
    ) -> tuple[GoalSettingResponse | ErrorResponse, GoalConversationContext]:
        """다중 턴 호출용. 응답과 다음 턴에 사용할 상태를 반환한다."""
        response = self.run(
            message, context.state, reference_date=reference_date,
            previous_question=context.previous_question,
            clarification_history=context.clarification_history,
        )
        next_context = advance_goal_context(context, response, message=message.strip() if isinstance(message, str) else "")
        return response, next_context
