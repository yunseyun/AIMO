
"""AIMO Agent의 전체 실행 흐름을 관리한다."""

import logging

from app.agents.agent_llm import AgentLLM

from app.agents.errors import (
    AgentErrorCode,
    get_error_message,
)

from app.agents.schemas import (
    MessageResponse,
    ToolCallResponse,
    ToolResult,
    ErrorResponse,
)

from app.agents.tools import (
    ToolRegistry,
    ToolExecutor,
)


logger = logging.getLogger(__name__)

MAX_TOOL_CALLS = 4


class AgentOrchestrator:
    """LLM 호출, 도구 실행 및 최종 응답을 관리한다."""

    # ==============================================
    # 1. 구성 요소 연결
    # ==============================================

    def __init__(
        self,
        llm: AgentLLM,
        registry: ToolRegistry,
    ):

        self.llm = llm

        self.registry = registry

        self.executor = ToolExecutor(registry)

    # ==============================================
    # 2. 공통 오류 응답
    # ==============================================

    @staticmethod
    def _error(
        code: AgentErrorCode,
    ) -> ErrorResponse:

        return ErrorResponse(
            code=code.value,
            message=get_error_message(code),
        )

    # ==============================================
    # 3. Agent 실행
    # ==============================================

    def run(
        self,
        message: str,
        *,
        user_id: str,
    ) -> MessageResponse | ErrorResponse:

        # ------------------------------------------
        # 3-1. 사용자 메시지 검증
        # ------------------------------------------

        if (
            not isinstance(message, str)
            or not message.strip()
        ):

            return self._error(
                AgentErrorCode.INVALID_MESSAGE,
            )

        message = message.strip()

        # ------------------------------------------
        # 3-2. 서버 사용자 정보 확인
        # ------------------------------------------

        if (
            not isinstance(user_id, str)
            or not user_id.strip()
            or user_id != user_id.strip()
        ):

            return self._error(
                AgentErrorCode.INVALID_USER_CONTEXT,
            )

        # ------------------------------------------
        # 3-3. 사용 가능한 도구 조회
        # ------------------------------------------

        tools = self.registry.get_function_schemas()

        allowed_tool_names = {
            tool["name"]
            for tool in tools
        }

        # ------------------------------------------
        # 3-4. 첫 번째 LLM 호출
        # ------------------------------------------

        try:

            response = self.llm.select(
                message,
                tools,
            )

        except Exception as error:

            logger.warning(
                "Agent selection failed: type=%s",
                type(error).__name__,
            )

            return self._error(
                AgentErrorCode.LLM_REQUEST_ERROR,
            )

        # ------------------------------------------
        # 3-5. 일반 대화 응답
        # ------------------------------------------

        if isinstance(
            response,
            MessageResponse,
        ):

            return response

        # ------------------------------------------
        # 3-6. 응답 유형 확인
        # ------------------------------------------

        if not isinstance(
            response,
            ToolCallResponse,
        ):

            return self._error(
                AgentErrorCode.INVALID_LLM_RESPONSE,
            )

        # ------------------------------------------
        # 3-7. 도구 호출 수 제한
        # ------------------------------------------

        if len(response.tool_calls) > MAX_TOOL_CALLS:

            return self._error(
                AgentErrorCode.TOOL_CALL_LIMIT_EXCEEDED,
            )

        # ------------------------------------------
        # 3-8. 허용된 도구인지 확인
        # ------------------------------------------

        for call in response.tool_calls:

            if call.name not in allowed_tool_names:

                return self._error(
                    AgentErrorCode.TOOL_NOT_AVAILABLE,
                )

        # ------------------------------------------
        # 3-9. 도구 실행
        # ------------------------------------------

        results: list[ToolResult] = []

        for call in response.tool_calls:

            try:

                result = self.executor.execute(
                    call,
                    user_id=user_id,
                )

            except Exception as error:

                logger.warning(
                    "Executor failed: type=%s",
                    type(error).__name__,
                )

                return self._error(
                    AgentErrorCode.TOOL_EXECUTION_ERROR,
                )

            if not isinstance(result, ToolResult):

                return self._error(
                    AgentErrorCode.INVALID_TOOL_RESULT,
                )

            if (
                result.call_id != call.call_id
                or result.tool_name != call.name
            ):

                return self._error(
                    AgentErrorCode.INVALID_TOOL_RESULT,
                )

            results.append(result)

        # ------------------------------------------
        # 3-10. 실행 실패 확인
        # ------------------------------------------

        failed_results = [
            result
            for result in results
            if result.status == "error"
        ]

        if failed_results:

            first_error = failed_results[0].error

            if first_error is None:

                return self._error(
                    AgentErrorCode.TOOL_EXECUTION_ERROR,
                )

            # 알 수 없는 오류 정보는 그대로 노출하지 않음
            try:

                error_code = AgentErrorCode(
                    first_error.code
                )

            except ValueError:

                error_code = (
                    AgentErrorCode.TOOL_EXECUTION_ERROR
                )

            return self._error(error_code)

        # ------------------------------------------
        # 3-11. 승인 필요 상태 확인
        # ------------------------------------------

        blocked_results = [
            result
            for result in results
            if result.status == "approval_required"
        ]

        if blocked_results:

            return MessageResponse(
                content=(
                    "사용자 승인이 필요한 작업입니다. "
                    "승인 전에는 실제 변경을 수행하지 않습니다."
                ),
            )

        # ------------------------------------------
        # 3-12. 두 번째 LLM 호출
        # ------------------------------------------

        try:

            final_response = self.llm.summarize(
                message,
                results,
            )

        except Exception as error:

            logger.warning(
                "Agent summary failed: type=%s",
                type(error).__name__,
            )

            return self._error(
                AgentErrorCode.LLM_SUMMARY_ERROR,
            )

        # ------------------------------------------
        # 3-13. 최종 응답 검증
        # ------------------------------------------

        if not isinstance(
            final_response,
            MessageResponse,
        ):

            return self._error(
                AgentErrorCode.INVALID_FINAL_RESPONSE,
            )

        # ------------------------------------------
        # 3-14. Mock 데이터 표시
        # ------------------------------------------

        has_mock_data = any(
            result.data is not None
            and result.data.get("mock") is True
            for result in results
        )

        if has_mock_data:

            return MessageResponse(
                content=(
                    "[테스트용 데이터]\n"
                    + final_response.content
                ),
            )

        # ------------------------------------------
        # 3-15. 최종 응답 반환
        # ------------------------------------------

        return final_response
