
"""Chat API에서 사용할 AI Agent 실행 환경."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings

from app.agents.agent_llm import BazeAgentLLM
from app.agents.async_bridge import run_sync_agent
from app.agents.goal_router import GoalRouter
from app.agents.goal_setting import BazeGoalSettingLLM, GoalSettingLLM, GoalSettingService
from app.agents.goal_state import GoalConversationContext
from app.agents.planner import BazePlannerLLM, PlannerLLM, PlannerService
from app.agents.planner_state import PlannerTurnInput
from app.agents.llm_client import LLMError
from app.agents.mock_llm import call_mock_llm
from app.agents.orchestrator import AgentOrchestrator

from app.agents.schemas import (
    ErrorResponse,
    MessageResponse,
    ToolCall,
    ToolCallResponse,
    ToolResult,
)

from app.agents.tools import create_real_registry
from app.utils.time import today_kst


# ==================================================
# 1. Chat 연동 테스트용 Mock LLM
# ==================================================

class MockChatLLM:

    def __init__(self, reference_date: date):
        self.reference_date = reference_date

    def select(
        self,
        message: str,
        tools: list[dict[str, Any]],
    ) -> MessageResponse | ToolCallResponse:

        tool_names = {
            tool["name"] for tool in tools
        }

        # 정해진 테스트 문장에서 실제 조회 Tool 호출
        if (
            message.strip() == "이번 주 할 일 알려줘"
            and "get_weekly_tasks" in tool_names
        ):

            week_start = (
                self.reference_date
                - timedelta(
                    days=self.reference_date.weekday()
                )
            )

            return ToolCallResponse(
                tool_calls=[
                    ToolCall(
                        call_id="mock_call_001",
                        name="get_weekly_tasks",
                        arguments={
                            "week_start": (
                                week_start.isoformat()
                            ),
                        },
                    )
                ]
            )

        return MessageResponse(
            content=call_mock_llm(message),
        )

    def summarize(
        self,
        message: str,
        results: list[ToolResult],
    ) -> MessageResponse:

        data = results[0].data

        if data is None:
            raise ValueError(
                "작업 조회 결과가 없습니다."
            )

        tasks = data["tasks"]

        if not tasks:
            return MessageResponse(
                content=(
                    "[Mock AI] 이번 주에 배정된 "
                    "작업이 없어요."
                )
            )

        task_lines = "\n".join(
            f"- {task['title']}: "
            f"{task['est_minutes']}분"
            for task in tasks
        )

        return MessageResponse(
            content=(
                "[Mock AI] 이번 주 작업이에요.\n"
                f"{task_lines}\n"
                f"전체 예상 시간: {data['total_minutes']}분\n"
                f"남은 작업량: {data['remaining_minutes']}분"
            )
        )


# ==================================================
# 2. Chat Agent 생성
# ==================================================

def build_chat_agent(
    *,
    db: AsyncSession,
    user_id: str,
    settings: Settings,
    history: list[dict[str, str]] | None = None,
) -> AgentOrchestrator:

    reference_date = today_kst()

    mode = settings.ai_mode.strip().lower()

    if mode in ("", "mock"):

        llm = MockChatLLM(
            reference_date=reference_date,
        )

    elif mode == "real":

        llm = BazeAgentLLM(
            reference_date=reference_date,
            history=history,
        )

    else:

        raise LLMError(
            "AI_MODE는 mock 또는 real이어야 합니다."
        )

    registry = create_real_registry(
        db=db,
        authenticated_user_id=user_id,
    )

    return AgentOrchestrator(
        llm=llm,
        registry=registry,
    )


# ==================================================
# 3. 상태 기반 목표·계획 대화 실행 준비
# ==================================================

def build_goal_chat_agent(
    *,
    db: AsyncSession,
    user_id: str,
    settings: Settings,
    history: list[dict[str, str]] | None = None,
    goal_llm: GoalSettingLLM | None = None,
    planner_llm: PlannerLLM | None = None,
) -> AgentOrchestrator:
    """기존 채팅 Agent에 Coach/Planner를 연결한다.

    /chat 전환 전 B1의 영속 상태 계약과 연결해야 한다.
    Mock에서는 테스트용 구조화 응답 모델을 명시적으로 주입한다.
    실제 모델 호출로 자동 폴백하지 않는다.
    """
    mode = settings.ai_mode.strip().lower()
    if mode in ("", "mock"):
        if settings.enable_semester_onboarding:
            from app.agents.mock_goal_onboarding import MockGoalOnboardingLLM, MockPlannerOnboardingLLM
            goal_llm = goal_llm if goal_llm is not None else MockGoalOnboardingLLM()
            planner_llm = planner_llm if planner_llm is not None else MockPlannerOnboardingLLM()
        if goal_llm is None or planner_llm is None:
            raise LLMError("Mock 목표·계획 모델을 먼저 연결해 주세요.")
    elif mode == "real":
        if goal_llm is None:
            goal_llm = BazeGoalSettingLLM()
        if planner_llm is None:
            planner_llm = BazePlannerLLM()
    else:
        raise LLMError("AI_MODE는 mock 또는 real이어야 합니다.")

    # 기존 일반 채팅 모델, 실제 서비스 도구, Async Bridge를 재사용한다.
    agent = build_chat_agent(
        db=db, user_id=user_id, settings=settings, history=history,
    )
    agent.goal_router = GoalRouter(goal_llm)
    agent.goal_service = GoalSettingService(goal_llm)
    agent.planner_service = PlannerService(planner_llm)
    return agent


async def run_goal_chat_turn(
    agent: AgentOrchestrator,
    message: str,
    *,
    user_id: str,
    context: GoalConversationContext,
    reference_date: date,
    planning_input: PlannerTurnInput | None = None,
    pending_plan_stale: bool = False,
) -> tuple[MessageResponse | ErrorResponse, GoalConversationContext]:
    """호출자가 소유권을 확인한 대화 상태를 전달하는 비동기 진입점.

    반환된 상태는 호출자가 성공한 메시지와 함께 영속 저장해야 한다.
    이 함수는 상태를 전역 보관하거나 목표를 직접 저장하지 않는다.
    """
    return await run_sync_agent(
        agent.run_turn,
        message,
        user_id=user_id,
        context=context,
        reference_date=reference_date,
        planning_input=planning_input,
        pending_plan_stale=pending_plan_stale,
    )
