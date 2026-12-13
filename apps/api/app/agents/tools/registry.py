
"""AIMO Agent의 Tool Registry."""

from typing import Any, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.tools.real_tools import (
    get_weekly_tasks as real_get_weekly_tasks,
)
from app.agents.tools.definitions import (
    ToolDefinition,
    ToolType,
    GetWeeklyTasksArguments,
    SetWeeklyAvailabilityArguments,
    ApplyPlanChangeArguments,
)

from app.agents.tools.mock_tools import (
    get_weekly_tasks,
    set_weekly_availability,
    apply_plan_change,
)


# ==================================================
# 1. Tool Registry 클래스
# ==================================================

class ToolRegistry:
    """Agent가 사용할 수 있는 도구를 관리한다."""

    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}

    # ----------------------------------------------
    # 도구 등록
    # ----------------------------------------------

    def register(
        self,
        tool: ToolDefinition,
    ) -> None:

        if tool.name in self._tools:
            raise ValueError(
                f"이미 등록된 도구입니다: {tool.name}"
            )

        self._tools[tool.name] = tool

    # ----------------------------------------------
    # 이름으로 도구 조회
    # ----------------------------------------------

    def get(
        self,
        name: str,
    ) -> ToolDefinition | None:

        return self._tools.get(name)

    # ----------------------------------------------
    # 도구 등록 여부 확인
    # ----------------------------------------------

    def contains(self, name: str) -> bool:

        return name in self._tools

    # ----------------------------------------------
    # 전체 등록 도구 목록 반환
    # ----------------------------------------------

    def list_tools(self) -> list[ToolDefinition]:

        return list(self._tools.values())

    # ----------------------------------------------
    # LLM에 전달할 Function Calling 목록 반환
    # ----------------------------------------------

    def get_function_schemas(
        self,
        *,
        include_write_tools: bool = False,
    ) -> list[dict[str, Any]]:

        return [
            tool.to_function_schema()
            for tool in self._tools.values()
            if (
                include_write_tools
                or tool.tool_type == ToolType.READ
            )
        ]


# ==================================================
# 공통 주간 작업 조회 도구 정의
# ==================================================

def _weekly_tasks_tool(
    handler: Callable[..., dict[str, Any]],
) -> ToolDefinition:

    return ToolDefinition(
        name="get_weekly_tasks",
        description=(
            "특정 주에 배정된 사용자의 작업 목록을 조회한다."
        ),
        tool_type=ToolType.READ,
        arguments_model=GetWeeklyTasksArguments,
        handler=handler,
    )

# ==================================================
# 2. Mock Registry 생성
# ==================================================

def create_mock_registry() -> ToolRegistry:
    """개발 및 테스트용 도구를 등록한다."""

    registry = ToolRegistry()

    # ----------------------------------------------
    # 주간 작업 조회
    # ----------------------------------------------

    registry.register(
    _weekly_tasks_tool(get_weekly_tasks)
)

    # ----------------------------------------------
    # 주간 가용 시간 변경
    # ----------------------------------------------

    registry.register(
        ToolDefinition(
            name="set_weekly_availability",
            description=(
                "사용자가 명확하게 지정한 "
                "해당 주의 가용 시간을 기록한다. "
                "작업 재배치는 수행하지 않는다."
            ),
            tool_type=ToolType.WRITE,
            arguments_model=SetWeeklyAvailabilityArguments,
            handler=set_weekly_availability,
        )
    )

    # ----------------------------------------------
    # 재계획 적용
    # ----------------------------------------------

    registry.register(
        ToolDefinition(
            name="apply_plan_change",
            description=(
                "사용자가 승인한 재계획 조정안을 적용한다. "
                "실행 전에 서버의 승인 검증이 필요하다."
            ),
            tool_type=ToolType.APPROVAL_REQUIRED,
            arguments_model=ApplyPlanChangeArguments,
            handler=apply_plan_change,
        )
    )

    return registry


# ==================================================
# 3. Real Registry 생성
# ==================================================

def create_real_registry(
    *,
    db: AsyncSession,
    authenticated_user_id: str,
) -> ToolRegistry:
    """실제 서비스 백엔드와 연결된 조회 도구를 등록한다."""

    registry = ToolRegistry()

    def weekly_tasks_handler(
        *,
        user_id: str,
        week_start: str,
    ) -> dict[str, Any]:

        # Registry 생성 시 지정된 사용자와
        # 도구 실행 사용자가 일치하는지 확인
        if user_id != authenticated_user_id:
            raise PermissionError(
                "사용자 정보가 일치하지 않습니다."
            )

        return real_get_weekly_tasks(
            db=db,
            user_id=authenticated_user_id,
            week_start=week_start,
        )

    registry.register(
        _weekly_tasks_tool(weekly_tasks_handler)
    )

    return registry
