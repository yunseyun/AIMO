
"""Chat API에서 사용할 AI Agent 실행 환경."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings

from app.agents.agent_llm import BazeAgentLLM
from app.agents.llm_client import LLMError
from app.agents.mock_llm import call_mock_llm
from app.agents.orchestrator import AgentOrchestrator

from app.agents.schemas import (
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
