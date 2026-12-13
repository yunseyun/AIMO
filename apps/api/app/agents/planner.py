
"""Planner의 LLM 호출 및 로드맵 초안 검증 서비스."""

import logging
from app import config
from typing import Protocol

from openai import APIError
from pydantic import ValidationError

from .errors import AgentErrorCode, get_error_message
from .llm_client import LLMError, get_client

from .planner_schemas import (
    PLANNER_RESPONSE_ADAPTER,
    PlannerDraftResponse,
    PlannerRequest,
    PlannerResponse,
    validate_planner_draft,
)

from .prompts.planner import build_planner_messages
from .schemas import ErrorResponse

from .tools.planner_capacity import (
    CapacityCheckedDraft,
    check_draft_capacity,
    is_valid_user_id,
)

from .planner_adjustment import (
    PlannerAdjustmentResult,
    adjust_checked_draft,
)

logger = logging.getLogger(__name__)


# ==================================================
# 1. Planner LLM 인터페이스
# ==================================================

class PlannerLLM(Protocol):
    """실제 LLM과 Mock LLM이 따라야 하는 공통 인터페이스."""

    def generate(
        self,
        messages: list[dict[str, str]],
    ) -> str:
        ...


class InvalidPlannerLLMResponse(ValueError):
    """유효하지 않은 Planner 모델 응답."""


# ==================================================
# 2. 실제 BAZE API 호출
# ==================================================

class BazePlannerLLM:
    """BAZE Gateway를 사용하는 Planner 전용 LLM."""

    def generate(
        self,
        messages: list[dict[str, str]],
    ) -> str:

        client = get_client()

        try:
            model = config.get_settings().openai_model.strip()

            if not model:
                raise LLMError(
                    "AI 모델 설정이 누락되었습니다."
                )

            response = client.responses.create(
                model=model,
                input=messages,
            )

            # 정상적으로 완료된 응답만 사용한다.
            if getattr(response, "status", None) != "completed":
                raise InvalidPlannerLLMResponse(
                    "완료되지 않은 AI 응답입니다."
                )

            # 현재 계획 생성 단계에서는
            # LLM의 직접적인 도구 호출을 허용하지 않는다.
            for item in getattr(response, "output", []) or []:

                if getattr(item, "type", None) == "function_call":
                    raise InvalidPlannerLLMResponse(
                        "현재 단계에서는 도구 호출을 허용하지 않습니다."
                    )

                for part in getattr(item, "content", []) or []:

                    if getattr(part, "type", None) == "refusal":
                        raise InvalidPlannerLLMResponse(
                            "계획 생성 응답이 거부되었습니다."
                        )

            text = getattr(response, "output_text", None)

            if not isinstance(text, str) or not text.strip():
                raise InvalidPlannerLLMResponse(
                    "AI 응답에 텍스트가 없습니다."
                )

            return text

        except APIError:
            raise LLMError(
                "AI API 호출 중 문제가 발생했습니다."
            ) from None

        finally:
            client.close()


# ==================================================
# 3. LLM 응답 파싱
# ==================================================

def parse_planner_response(
    raw_response: str,
) -> PlannerResponse:
    """LLM이 반환한 JSON 문자열을 검증한다."""

    if (
        not isinstance(raw_response, str)
        or not raw_response.strip()
    ):
        raise InvalidPlannerLLMResponse(
            "AI 응답에 텍스트가 없습니다."
        )

    return PLANNER_RESPONSE_ADAPTER.validate_json(
        raw_response
    )


# ==================================================
# 4. 공통 오류 응답
# ==================================================

def _error(code: AgentErrorCode) -> ErrorResponse:

    return ErrorResponse(
        code=code.value,
        message=get_error_message(code),
    )


# ==================================================
# 5. 응답 재생성 지시
# ==================================================

PLANNER_RETRY_INSTRUCTION = (
    "\n\n# 응답 재검증\n"
    "직전 생성 결과가 서버의 검증을 통과하지 못했다. "
    "입력 데이터와 JSON Schema를 다시 확인하고 "
    "올바른 JSON 객체 하나만 반환한다. "
    "모든 입력 candidate_id별 계획을 정확히 하나씩 생성한다. "
    "허용된 month_index와 week_start 범위를 지킨다. "
    "milestone_index는 존재하는 중간 결과물을 참조해야 한다. "
    "가용 시간이 0분인 주에는 작업을 배정하지 않는다. "
    "필수 정보가 부족하면 planner_clarification을 반환한다. "
    "Markdown 코드 블록이나 추가 설명을 붙이지 않는다. "
    "실제 저장 또는 시간 검증이 완료되었다고 주장하지 않는다."
)


# ==================================================
# 6. Planner 실행 서비스
# ==================================================

class PlannerService:
    """목표를 월별 결과물과 주간 작업 초안으로 분해한다."""

    def __init__(self, llm: PlannerLLM):
        self.llm = llm


    def run_with_adjustment(
        self,
        request: PlannerRequest,
        *,
        user_id: str,
    ) -> PlannerAdjustmentResult | PlannerResponse | ErrorResponse:
        """계획 생성, 시간 검증 및 필요한 신규 작업 조정."""

        response = self.run_with_capacity(
            request,
            user_id=user_id,
        )

        # 확인 질문이나 오류는 그대로 반환한다.
        if not isinstance(
            response,
            CapacityCheckedDraft,
        ):
            return response

        # 검증된 입력 복사본을 사용한다.
        request = PlannerRequest.model_validate(
            request.model_dump()
        )

        return adjust_checked_draft(
            request,
            response,
            user_id=user_id,
            generate=self.llm.generate,
        )


    def run_with_capacity(
        self,
        request: PlannerRequest,
        *,
        user_id: str,
    ) -> CapacityCheckedDraft | PlannerResponse | ErrorResponse:
        """계획 초안 생성 후 주차별 작업량을 검증한다."""

        if not is_valid_user_id(user_id):

            return _error(
                AgentErrorCode.INVALID_USER_CONTEXT
            )

        response = self.run(request)

        # 확인 질문 또는 오류 응답이면
        # 시간 검증을 실행하지 않는다.
        if not isinstance(
            response,
            PlannerDraftResponse,
        ):
            return response

        return check_draft_capacity(
            request,
            response,
            user_id=user_id,
        )


    def run(
        self,
        request: PlannerRequest,
    ) -> PlannerResponse | ErrorResponse:

        # ------------------------------------------
        # 1. 입력 데이터 검증 및 메시지 생성
        # ------------------------------------------

        try:
            if not isinstance(request, PlannerRequest):
                raise TypeError(
                    "PlannerRequest가 필요합니다."
                )

            # 생성 이후 변경되었을 가능성이 있는
            # 입력 데이터까지 다시 검증한다.
            request = PlannerRequest.model_validate(
                request.model_dump()
            )

            messages = build_planner_messages(request)

        except (TypeError, ValueError):

            return _error(
                AgentErrorCode.INVALID_USER_CONTEXT
            )

        # ------------------------------------------
        # 2. LLM 호출 및 응답 검증
        # ------------------------------------------

        for attempt in range(2):

            # 원본 메시지를 수정하지 않도록 복사한다.
            request_messages = [
                dict(item) for item in messages
            ]

            if attempt:
                request_messages[0]["content"] += (
                    PLANNER_RETRY_INSTRUCTION
                )

            try:
                raw_response = self.llm.generate(
                    request_messages
                )

                response = parse_planner_response(
                    raw_response
                )

                # 계획 초안인 경우 실제 입력 목표와
                # 계획 범위가 일치하는지도 검증한다.
                if isinstance(
                    response,
                    PlannerDraftResponse,
                ):
                    validate_planner_draft(
                        request,
                        response,
                    )

                return response

            # --------------------------------------
            # 3. 응답 검증 실패 처리
            # --------------------------------------

            except ValueError as error:

                if isinstance(error, ValidationError):

                    reason = ",".join(
                        sorted({
                            item["type"]
                            for item in error.errors(
                                include_input=False,
                                include_context=False,
                                include_url=False,
                            )
                        })
                    )

                elif isinstance(
                    error,
                    InvalidPlannerLLMResponse,
                ):
                    reason = "invalid_api_output"

                else:
                    reason = "draft_validation_failed"

                # 사용자 정보 및 LLM 원본 응답은
                # 로그에 기록하지 않는다.
                logger.debug(
                    "planner_validation "
                    "attempt=%s error=%s reason=%s",
                    attempt + 1,
                    type(error).__name__,
                    reason,
                )

                if attempt == 1:

                    return _error(
                        AgentErrorCode.INVALID_LLM_RESPONSE
                    )

            # --------------------------------------
            # 4. API 호출 자체의 실패 처리
            # --------------------------------------

            except (LLMError, APIError):

                return _error(
                    AgentErrorCode.LLM_REQUEST_ERROR
                )

        return _error(
            AgentErrorCode.INVALID_LLM_RESPONSE
        )
