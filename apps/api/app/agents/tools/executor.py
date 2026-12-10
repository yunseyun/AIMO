
"""AIMO Agent 도구 검증 및 실행 모듈."""

import json
import logging

from pydantic import ValidationError

from app.agents.errors import (
    AgentErrorCode,
    get_error_message,
)

from app.agents.schemas import (
    ToolCall,
    ToolError,
    ToolResult,
)

from app.agents.tools.approval import (
    ApprovalGate,
    ApprovalStatus,
)

from app.agents.tools.registry import ToolRegistry


logger = logging.getLogger(__name__)


class ToolExecutor:
    """등록된 도구의 인자를 검증하고 안전하게 실행한다."""

    # ==============================================
    # 1. Registry 및 승인 게이트 연결
    # ==============================================

    def __init__(
        self,
        registry: ToolRegistry,
    ):

        self.registry = registry

        self.approval_gate = ApprovalGate()

    # ==============================================
    # 2. 공통 오류 결과 생성
    # ==============================================

    @staticmethod
    def _error_result(
        call: ToolCall,
        code: AgentErrorCode,
    ) -> ToolResult:

        return ToolResult(
            call_id=call.call_id,
            tool_name=call.name,
            status="error",
            error=ToolError(
                code=code.value,
                message=get_error_message(code),
            ),
        )

    # ==============================================
    # 3. 도구 실행
    # ==============================================

    def execute(
        self,
        call: ToolCall,
        *,
        user_id: str,
    ) -> ToolResult:

        # ------------------------------------------
        # 3-1. 서버 사용자 정보 확인
        # ------------------------------------------

        if (
            not isinstance(user_id, str)
            or not user_id.strip()
            or user_id != user_id.strip()
        ):

            return self._error_result(
                call,
                AgentErrorCode.INVALID_USER_CONTEXT,
            )

        # ------------------------------------------
        # 3-2. 등록된 도구인지 확인
        # ------------------------------------------

        tool = self.registry.get(call.name)

        if tool is None:

            return self._error_result(
                call,
                AgentErrorCode.UNKNOWN_TOOL,
            )

        # ------------------------------------------
        # 3-3. 도구 인자 검증
        # ------------------------------------------

        try:

            validated_arguments = (
                tool.arguments_model.model_validate(
                    call.arguments
                )
            )

        except ValidationError:

            return self._error_result(
                call,
                AgentErrorCode.INVALID_ARGUMENTS,
            )

        arguments = validated_arguments.model_dump()

        # ------------------------------------------
        # 3-4. 승인 게이트 실행
        # ------------------------------------------

        decision = self.approval_gate.evaluate(tool)

        if (
            decision.status
            == ApprovalStatus.APPROVAL_REQUIRED
        ):

            return ToolResult(
                call_id=call.call_id,
                tool_name=call.name,
                status="approval_required",
                data={
                    "message": decision.message,
                    "executed": False,
                },
            )

        # 실행이 허용되지 않은 경우 차단
        if not decision.allowed:

            return self._error_result(
                call,
                AgentErrorCode.WRITE_NOT_ALLOWED,
            )

        # ------------------------------------------
        # 3-5. 실제 도구 실행
        # ------------------------------------------

        try:

            result = tool.handler(
                user_id=user_id,
                **arguments,
            )

        except Exception as error:

            # 실제 사용자 데이터, API 키,
            # 오류 본문은 로그에 포함하지 않는다.
            logger.warning(
                "Tool execution failed: type=%s",
                type(error).__name__,
            )

            return self._error_result(
                call,
                AgentErrorCode.TOOL_EXECUTION_ERROR,
            )

        # ------------------------------------------
        # 3-6. 반환 데이터 검증
        # ------------------------------------------

        if not isinstance(result, dict):

            return self._error_result(
                call,
                AgentErrorCode.INVALID_TOOL_RESULT,
            )

        try:

            # JSON 직렬화 가능 여부 검사
            json.dumps(
                result,
                ensure_ascii=False,
                allow_nan=False,
            )

            # Pydantic 실행 결과 검증
            validated_result = ToolResult(
                call_id=call.call_id,
                tool_name=call.name,
                status="success",
                data=result,
            )

            # Pydantic JSON 출력 가능 여부 확인
            validated_result.model_dump_json()

        except (
            TypeError,
            ValueError,
            OverflowError,
            RecursionError,
        ):

            return self._error_result(
                call,
                AgentErrorCode.INVALID_TOOL_RESULT,
            )

        # ------------------------------------------
        # 3-7. 정상 실행 결과 반환
        # ------------------------------------------

        return validated_result
