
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

from .planner import PlannerService

from .planner_adjustment import PlannerAdjustmentResult

from .planner_schemas import PlannerClarificationResponse

from .planner_state import (
    PlannerTurnInput,
    PendingPlannerPlan,
    build_planner_request,
    render_planner_result,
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
        planner_service: PlannerService | None = None,
    ):

        self.llm = llm

        self.registry = registry

        self.executor = ToolExecutor(registry)
        self.goal_service = goal_service
        self.goal_router = goal_router
        self.planner_service  = planner_service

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

        # 실제 DB 조회 결과에 있는 작업 ID만 카드로 전달한다. LLM의 임의 ID는 사용하지 않는다.
        from .task_chat import task_block
        blocks = [b for b in final_response.ui_blocks if b.type != "task_card"]
        seen: set[int] = set()
        for result in results:
            if result.tool_name != "get_weekly_tasks" or result.status != "success" or not result.data or result.data.get("mock") is not False:
                continue
            for task in result.data.get("tasks", []):
                task_id = task.get("id") if isinstance(task, dict) else None
                if type(task_id) is int and task_id > 0 and task_id not in seen:
                    blocks.append(task_block(task_id))
                    seen.add(task_id)
        final_response = final_response.model_copy(update={"ui_blocks": blocks})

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
                ui_blocks=final_response.ui_blocks,
            )

        # ------------------------------------------
        # 3-15. 최종 응답 반환
        # ------------------------------------------

        return final_response


    def _run_planner_turn(
        self,
        *,
        user_id: str,
        context: GoalConversationContext,
        reference_date: date,
        planning_input: PlannerTurnInput | None,
    ) -> tuple[
        MessageResponse | ErrorResponse,
        GoalConversationContext,
    ]:
        """Coach가 수집한 목표를 Planner로 전달한다."""

        if self.planner_service is None:

            return (
                self._error(
                    AgentErrorCode.TOOL_NOT_AVAILABLE
                ),
                context,
            )

        # 목표 생성에 필요한 정보가 준비되었는지 확인한다.
        if (
            not context.state.candidates

            or context.previous_question is not None

            or any(
                candidate.required_missing_fields()

                for candidate in context.state.candidates
            )
        ):

            return (
                MessageResponse(
                    content=(
                        "로드맵을 만들기 전에 목표와 "
                        "완료 기준, 기한 등 필요한 정보를 "
                        "먼저 확인해 주세요."
                    )
                ),
                context,
            )

        # 학기 및 가용 시간 정보를 임의로 만들지 않는다.
        if planning_input is None:

            return (
                MessageResponse(
                    content=(
                        "계획을 생성하려면 학기 기간과 "
                        "주차별 가용 시간 맥락이 필요해요. "
                        "아직 해당 정보가 연결되지 않았어요."
                    )
                ),
                context,
            )

        try:

            request = build_planner_request(
                context.state,
                planning_input,
                reference_date=reference_date,
            )

        except (TypeError, ValueError):

            return (
                self._error(
                    AgentErrorCode.INVALID_USER_CONTEXT
                ),
                context,
            )

        try:

            result = self.planner_service.run_with_adjustment(
                request.model_copy(deep=True),
                user_id=user_id,
            )

            if isinstance(result, ErrorResponse):

                return result, context

            if isinstance(
                result,
                PlannerClarificationResponse,
            ):

                updated = context.model_copy(
                    deep=True,
                    update={
                        "pending_plan": None,
                        "draft_presented": False,
                    },
                )

                return (
                    MessageResponse(
                        content=(
                            "목표 정보는 유지했지만 계획 생성에 추가 확인이 필요해요. "
                            "AI가 요청한 확인 사항: " + " ".join(result.content.split())[:500] +
                            " 아직 계획은 저장되지 않았어요. 답변 후 '계획 다시 생성'이라고 요청할 수 있어요."
                        )
                    ),
                    updated,
                )

            if not isinstance(
                result,
                PlannerAdjustmentResult,
            ):

                return (
                    self._error(
                        AgentErrorCode.INVALID_LLM_RESPONSE
                    ),
                    context,
                )

            pending = PendingPlannerPlan(
                request=request,
                result=result,
            )

            rendered = render_planner_result(pending)

            updated = (
                GoalConversationContext.model_validate({
                    **context.model_dump(),
                    "draft_presented": False,
                    "pending_plan": pending.model_dump(),
                })
            )

            return rendered, updated

        except (TypeError, ValueError):

            return (
                self._error(
                    AgentErrorCode.INVALID_LLM_RESPONSE
                ),
                context,
            )

        except Exception as error:

            logger.warning(
                "Planner turn failed: type=%s",
                type(error).__name__,
            )

            return (
                self._error(
                    AgentErrorCode.LLM_REQUEST_ERROR
                ),
                context,
            )



    def run_turn(
        self,
        message: str,
        *,
        user_id: str,
        context: GoalConversationContext,
        reference_date: date,
        planning_input: PlannerTurnInput | None = None,
        pending_plan_stale: bool = False,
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
            if self.planner_service is None:

                route = self.goal_router.classify(
                    message,
                    original.model_copy(deep=True),
                )

            else:

                route = self.goal_router.classify(
                    message,
                    original.model_copy(deep=True),
                    planner_enabled=True,
                )
        except (ValidationError, ValueError, TypeError):
            return self._error(AgentErrorCode.INVALID_LLM_RESPONSE), original
        except Exception as error:
            logger.warning("Goal routing failed: type=%s", type(error).__name__)
            return self._error(AgentErrorCode.LLM_REQUEST_ERROR), original

        # ------------------------------------------
        # Planner 계획 생성
        # ------------------------------------------

        if route == "planner":

            return self._run_planner_turn(
                user_id=user_id,
                context=original,
                reference_date=max(reference_date, planning_input.semester_start) if planning_input else reference_date,
                planning_input=planning_input,
            )

        # ------------------------------------------
        # Planner 계획 초안 확인
        # ------------------------------------------

        if route == "planner_approval":

            pending = original.pending_plan

            if (
                self.planner_service is None
                or pending is None
            ):

                return (
                    MessageResponse(
                        content=(
                            "먼저 검토할 계획 초안을 "
                            "만들어 주세요."
                        )
                    ),
                    original,
                )

            # B1의 전체 스냅샷(계획 버전, 학기 ID, 부하 정책 등)이
            # 변경된 경우, 기존 초안을 새 스냅샷에 붙여 다시 발급하지 않는다.
            # 명시적인 planner 경로의 재생성은 위에서 별도로 처리한다.
            if pending_plan_stale:
                return (
                    MessageResponse(content=(
                        "계획에 사용된 정보가 변경되었어요. 목표 정보는 유지했어요. "
                        "'계획 다시 생성'이라고 말해 주세요. 이전 초안은 확정할 수 없어요."
                    )),
                    original.model_copy(update={"pending_plan": None}),
                )

            # 날짜 또는 서버 제공 정보가 달라졌다면
            # 이전 검증 결과를 그대로 사용하지 않는다.
            if (max(reference_date, planning_input.semester_start) if planning_input else reference_date) != pending.request.reference_date:

                return (
                    MessageResponse(
                        content=(
                            "계획의 기준 날짜가 달라졌어요. "
                            "계획을 다시 생성해 주세요."
                        )
                    ),
                    original.model_copy(
                        update={"pending_plan": None}
                    ),
                )

            if planning_input is not None:

                try:

                    latest_request = build_planner_request(
                        original.state,
                        planning_input,
                        reference_date=max(reference_date, planning_input.semester_start),
                    )

                except (TypeError, ValueError):

                    return (
                        self._error(
                            AgentErrorCode.INVALID_USER_CONTEXT
                        ),
                        original,
                    )

                if latest_request != pending.request:

                    return (
                        MessageResponse(
                            content=(
                                "계획에 사용된 정보가 변경되었어요. "
                                "계획을 다시 생성해 주세요."
                            )
                        ),
                        original.model_copy(
                            update={"pending_plan": None}
                        ),
                    )

            if not pending.result.ready_for_plan_confirmation:

                return (
                    MessageResponse(
                        content=(
                            "아직 가용 시간이나 시간 초과 문제에 "
                            "대한 확인이 필요해요. "
                            "계획은 저장하지 않았어요."
                        )
                    ),
                    original,
                )

            return (
                MessageResponse(
                    content=(
                        "현재 계획은 검토할 수 있는 초안이에요. "
                        "아직 실제 저장 및 승인 적용 기능이 "
                        "연결되지 않았어요. "
                        "별도 변경 제안도 적용하지 않았어요."
                    )
                ),
                original,
            )

        # ------------------------------------------
        # Planner 계획 초안 거절
        # ------------------------------------------

        if route == "planner_reject":

            if (
                self.planner_service is None
                or original.pending_plan is None
            ):

                return (
                    MessageResponse(
                        content="현재 거절할 계획 초안이 없어요."
                    ),
                    original,
                )

            updated = original.model_copy(
                deep=True,
                update={
                    "pending_plan": None,
                    "draft_presented": False,
                },
            )

            return (
                MessageResponse(
                    content=(
                        "현재 계획 초안을 제외했어요. "
                        "목표 정보는 유지했으며 "
                        "실제로 저장된 데이터는 변경하지 않았어요."
                    )
                ),
                updated,
            )

        if route == "general":
            result = self.run(message, user_id=user_id)
            if isinstance(result, ErrorResponse):
                return result, original
            return result, original.model_copy(
                update={
                    "draft_presented": False,
                    "pending_plan": None,
                }
            )
        if route == "clarify":

            return (
                MessageResponse(
                    content=(
                        "목표를 설정하거나 수정하려는 건가요, "
                        "아니면 계획을 생성하거나 기존 기록을 "
                        "확인하려는 건가요? "
                        "원하는 요청을 구체적으로 알려 주세요."
                    )
                ),
                original.model_copy(
                    update={
                        "draft_presented": False,
                        "pending_plan": None,
                    }
                ),
            )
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
                question = _render_goal_clarification(response, message=message, previous_question=original.previous_question)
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



def _render_goal_clarification(response: GoalClarificationResponse, *, message: str = "", previous_question=None) -> str:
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
    if len(response.state.candidates) == 1 and isinstance(previous_question, GoalQuestionResponse):
        if previous_question.field == 'deadline':
            return f"{candidates}의 기한을 정확히 확인하지 못했어요. 연도·월·일 또는 미정으로 알려 주세요."
        return _render_goal_question(previous_question)
    return f"현재 목표 후보는 {candidates}예요. 어느 목표의 어떤 정보를 말씀하시는지 알려 주세요."
