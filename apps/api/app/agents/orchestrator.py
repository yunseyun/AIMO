
"""AIMO Agent의 전체 실행 흐름을 관리한다."""

import logging
from datetime import date

from .goal_router import GoalRouter, has_pending_draft
from .goal_setting import GoalSettingService, bare_deadline_label, deadline_target_question
from .goal_state import GoalConversationContext, advance_goal_context
from .goal_schemas import GoalDraftResponse, GoalQuestionResponse, GoalClarificationResponse
from .goal_draft import build_goal_draft, render_goal_draft
from pydantic import ValidationError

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
        *,
        goal_service: GoalSettingService | None = None,
        goal_router: GoalRouter | None = None,
    ):

        self.llm = llm

        self.registry = registry

        self.executor = ToolExecutor(registry)
        self.goal_service = goal_service
        self.goal_router = goal_router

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


    def run_turn(
        self,
        message: str,
        *,
        user_id: str,
        context: GoalConversationContext,
        reference_date: date,
    ) -> tuple[MessageResponse | ErrorResponse, GoalConversationContext]:
        """대화 상태를 호출자로부터 받고 반환하는 통합 진입점.

        호출자는 인증 사용자 및 대화의 소유권을 검증하고 상태를 관리한다.
        기존 run()은 일반 대화/도구 호출 인터페이스로 유지한다.
        """
        if not isinstance(message, str) or not message.strip():
            return self._error(AgentErrorCode.INVALID_MESSAGE), context
        if not isinstance(user_id, str) or not user_id.strip() or user_id != user_id.strip():
            return self._error(AgentErrorCode.INVALID_USER_CONTEXT), context
        if not isinstance(context, GoalConversationContext) or type(reference_date) is not date:
            return self._error(AgentErrorCode.INVALID_USER_CONTEXT), context
        try:
            original = GoalConversationContext.model_validate(context.model_dump())
        except (ValueError, TypeError):
            return self._error(AgentErrorCode.INVALID_USER_CONTEXT), context
        message = message.strip()
        if self.goal_router is None or self.goal_service is None:
            return self._error(AgentErrorCode.TOOL_NOT_AVAILABLE), original
        try:
            route = self.goal_router.classify(message, original.model_copy(deep=True))
        except (ValidationError, ValueError, TypeError):
            return self._error(AgentErrorCode.INVALID_LLM_RESPONSE), original
        except Exception as error:
            logger.warning("Goal routing failed: type=%s", type(error).__name__)
            return self._error(AgentErrorCode.LLM_REQUEST_ERROR), original
        if route == "general":
            result = self.run(message, user_id=user_id)
            if isinstance(result, ErrorResponse):
                return result, original
            return result, original.model_copy(update={"draft_presented": False})
        if route == "clarify":
            return MessageResponse(content="새 목표를 설정하거나 수정하려는 건가요, 아니면 기존 계획이나 기록을 확인하려는 건가요? 원하는 요청을 구체적으로 다시 말해 주세요."), original.model_copy(update={"draft_presented": False})
        if route == "approval":
            if not has_pending_draft(original):
                return MessageResponse(content="먼저 검토할 목표 초안을 만들어 주세요."), original
            return MessageResponse(content="목표 초안은 아직 저장되지 않았어요. 현재는 목표 저장 기능이 연결되지 않아 확정 저장할 수 없어요. 수정할 내용이 있으면 알려 주세요."), original.model_copy(update={"draft_presented": False})
        if route != "goal":
            return self._error(AgentErrorCode.INVALID_LLM_RESPONSE), original
        try:
            response, _ = self.goal_service.run_turn(
                message, original.model_copy(deep=True), reference_date=reference_date,
            )
            if isinstance(response, ErrorResponse):
                return response, original
            if isinstance(response, GoalDraftResponse):
                updated = advance_goal_context(original, response, message=message)
                rendered = render_goal_draft(build_goal_draft(updated.state))
                updated = GoalConversationContext.model_validate({**updated.model_dump(), "draft_presented": True})
                return rendered, updated
            if isinstance(response, GoalQuestionResponse):
                question = _render_goal_question(response)
                response = response.model_copy(update={"content": question})
                updated = advance_goal_context(original, response, message=message)
                return MessageResponse(content=question), updated
            if isinstance(response, GoalClarificationResponse):
                question = _render_goal_clarification(response, message=message)
                response = response.model_copy(update={"content": question})
                updated = advance_goal_context(original, response, message=message)
                return MessageResponse(content=question), updated
            return self._error(AgentErrorCode.INVALID_LLM_RESPONSE), original
        except (ValueError, TypeError):
            return self._error(AgentErrorCode.INVALID_LLM_RESPONSE), original
        except Exception as error:
            logger.warning("Goal turn failed: type=%s", type(error).__name__)
            return self._error(AgentErrorCode.LLM_REQUEST_ERROR), original



def _render_goal_question(response: GoalQuestionResponse) -> str:
    """질문 대상과 필드를 기준으로 일관된 확인 문구를 생성한다."""
    index = next(i for i, candidate in enumerate(response.state.candidates, start=1)
                 if candidate.candidate_id == response.candidate_id)
    questions = {
        "title": "어떤 목표를 이루고 싶어요?",
        "description": "목표에 대해 조금 더 설명해 주세요.",
        "completion_criteria": "어떤 결과물이 있으면 목표를 달성했다고 판단할 수 있을까요?",
        "deadline": "언제까지 달성하고 싶어요? 아직 미정이라면 그렇게 알려 주세요.",
        "priority": "이 목표의 우선순위는 어느 정도인가요?",
        "current_level": "현재 어느 정도까지 진행했어요?",
        "weekly_available_minutes": "이 목표에 참고할 주간 가용 시간은 어느 정도인가요?",
    }
    candidate = response.state.candidates[index - 1]
    title = f" ({candidate.title})" if candidate.title else ""
    if response.field == "completion_criteria":
        return f"목표 {index}번{title}: {questions[response.field]} 예를 들면 특정 점수, 완성된 결과물, 제출 여부 등이 있어요."
    return f"목표 {index}번{title}: {questions[response.field]}"



def _render_goal_clarification(response: GoalClarificationResponse, *, message: str = "") -> str:
    """모호한 발화는 추측하지 않고 후보와 수정 대상을 확인한다."""
    if not response.state.candidates:
        return "어떤 목표를 설정하고 싶은지 조금 더 구체적으로 알려 주세요."
    candidates = ", ".join(
        f"{i}번 ({candidate.title or '제목 미정'})"
        for i, candidate in enumerate(response.state.candidates, start=1)
    )
    label = bare_deadline_label(message)
    if label and len(response.state.candidates) > 1:
        return deadline_target_question(response.state, label)
    return f"현재 목표 후보는 {candidates}예요. 어느 목표의 어떤 정보를 말씀하시는지 알려 주세요."
