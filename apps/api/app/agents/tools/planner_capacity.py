
"""Planner 전용 주차별 시간 검증 Mock Tool."""

from typing import Literal

from pydantic import Field

from app.agents.errors import (
    AgentErrorCode,
    get_error_message,
)

from app.agents.schemas import (
    AgentBaseModel,
    ErrorResponse,
    ToolCall,
)

from app.agents.planner_schemas import (
    PlannerRequest,
    PlannerDraftResponse,
    WeeklyPlanningContext,
    validate_planner_draft,
)

from .definitions import (
    ToolDefinition,
    ToolType,
    WeeklyArguments,
)

from .registry import ToolRegistry
from .executor import ToolExecutor


# Mock 환경에서 사용하는 기본 여유 비율.
# 실제 연동 시에는 서비스 백엔드 설정을 사용한다.
DEFAULT_MOCK_BUFFER_PERCENT = 20


# ==================================================
# 1. 시간 검증 도구 입력 스키마
# ==================================================

class ValidateScheduleArguments(WeeklyArguments):
    """특정 주에 추가될 신규 작업량."""

    proposed_minutes: int = Field(
        ge=0,
        description="신규 작업의 예상 시간 합계(분)",
    )


# ==================================================
# 2. 시간 검증 결과 스키마
# ==================================================

class WeeklyCapacityResult(WeeklyArguments):
    """특정 주차의 기존 및 신규 작업량 검증 결과."""

    available_minutes: int | None

    availability_confirmed: bool | None

    existing_remaining_minutes: int = Field(ge=0)

    proposed_minutes: int = Field(ge=0)

    remaining_minutes: int = Field(ge=0)

    usable_minutes: int | None

    overload_minutes: int | None

    over_available_minutes: int | None

    load_status: Literal[
        "within",
        "using_buffer",
        "needs_adjustment",
    ] | None

    feasible: bool | None

    mock: Literal[True]


class CapacityCheckedDraft(AgentBaseModel):
    """로드맵 초안과 서버가 계산한 시간 검증 결과."""

    draft: PlannerDraftResponse

    weekly_results: list[WeeklyCapacityResult] = Field(
        min_length=1
    )

    @property
    def requires_adjustment(self) -> bool:

        return any(
            result.load_status == "needs_adjustment"
            for result in self.weekly_results
        )

    @property
    def requires_availability_confirmation(self) -> bool:

        return any(
            result.availability_confirmed is not True
            for result in self.weekly_results
        )

    @property
    def uses_buffer(self) -> bool:

        return any(
            result.load_status == "using_buffer"
            for result in self.weekly_results
        )


# ==================================================
# 3. 공통 검증 및 오류 처리
# ==================================================

def is_valid_user_id(user_id: str) -> bool:

    return (
        isinstance(user_id, str)
        and bool(user_id.strip())
        and user_id == user_id.strip()
    )


def _check_buffer_percent(buffer_percent: int) -> None:

    if (
        type(buffer_percent) is not int
        or not 0 <= buffer_percent <= 100
    ):
        raise ValueError(
            "여유 비율은 0~100 사이의 정수여야 합니다."
        )


def _error(code: AgentErrorCode) -> ErrorResponse:

    return ErrorResponse(
        code=code.value,
        message=get_error_message(code),
    )


# ==================================================
# 4. 실제 작업량 계산
# ==================================================

def calculate_week_capacity(
    context: WeeklyPlanningContext,
    proposed_minutes: int,
    *,
    buffer_percent: int = DEFAULT_MOCK_BUFFER_PERCENT,
) -> WeeklyCapacityResult:
    """기존 서비스 백엔드의 부하 계산 규칙을 따르는 Mock 계산."""

    _check_buffer_percent(buffer_percent)

    if (
        type(proposed_minutes) is not int
        or proposed_minutes < 0
    ):
        raise ValueError(
            "신규 작업량은 0 이상의 정수여야 합니다."
        )

    context = WeeklyPlanningContext.model_validate(
        context.model_dump()
    )

    available = context.available_minutes
    existing = context.remaining_minutes

    total = existing + proposed_minutes

    common = {
        "week_start": context.week_start.isoformat(),
        "available_minutes": available,
        "availability_confirmed": (
            context.availability_confirmed
        ),
        "existing_remaining_minutes": existing,
        "proposed_minutes": proposed_minutes,
        "remaining_minutes": total,
        "mock": True,
    }

    # 가용 시간이 없는 경우 검증 불가 상태를 반환한다.
    # 가용 시간 0분과 구분해야 한다.
    if available is None:

        return WeeklyCapacityResult(
            **common,
            usable_minutes=None,
            overload_minutes=None,
            over_available_minutes=None,
            load_status=None,
            feasible=None,
        )

    # 정수 나눗셈으로 배정 한도를 내림 처리한다.
    usable = available * (100 - buffer_percent) // 100

    overload = max(0, total - usable)

    over_available = max(0, total - available)

    if over_available > 0:
        status = "needs_adjustment"

    elif overload > 0:
        status = "using_buffer"

    else:
        status = "within"

    return WeeklyCapacityResult(
        **common,
        usable_minutes=usable,
        overload_minutes=overload,
        over_available_minutes=over_available,
        load_status=status,
        feasible=(over_available == 0),
    )


# ==================================================
# 5. Planner 전용 Mock Tool 등록
# ==================================================

def create_planner_capacity_registry(
    request: PlannerRequest,
    *,
    user_id: str,
    buffer_percent: int = DEFAULT_MOCK_BUFFER_PERCENT,
) -> ToolRegistry:
    """현재 계획 요청의 주간 맥락만 사용하는 Mock Registry."""

    if not is_valid_user_id(user_id):
        raise ValueError("유효하지 않은 사용자 정보입니다.")

    _check_buffer_percent(buffer_percent)

    # 호출 이후 외부 객체가 변경되어도 영향을 받지 않도록
    # 검증된 요청의 복사본을 사용한다.
    snapshot = PlannerRequest.model_validate(
        request.model_dump()
    )

    weekly_context = {
        context.week_start.isoformat(): context
        for context in snapshot.weekly_context
    }

    owner_id = user_id

    def validate_schedule(
        *,
        user_id: str,
        week_start: str,
        proposed_minutes: int,
    ) -> dict:

        if user_id != owner_id:
            raise ValueError(
                "현재 요청의 사용자 정보와 일치하지 않습니다."
            )

        context = weekly_context.get(week_start)

        if context is None:
            raise ValueError(
                "허용되지 않은 주차입니다."
            )

        result = calculate_week_capacity(
            context,
            proposed_minutes,
            buffer_percent=buffer_percent,
        )

        return result.model_dump(mode="json")

    registry = ToolRegistry()

    registry.register(
        ToolDefinition(
            name="validate_schedule",
            description=(
                "특정 주차의 기존 남은 작업량과 신규 작업량을 "
                "합산하여 가용 시간과 비교한다. "
                "실제 데이터를 변경하지 않는다."
            ),
            tool_type=ToolType.READ,
            arguments_model=ValidateScheduleArguments,
            handler=validate_schedule,
        )
    )

    return registry


# ==================================================
# 6. 로드맵 전체의 시간 검증
# ==================================================

def check_draft_capacity(
    request: PlannerRequest,
    draft: PlannerDraftResponse,
    *,
    user_id: str,
    buffer_percent: int = DEFAULT_MOCK_BUFFER_PERCENT,
) -> CapacityCheckedDraft | ErrorResponse:
    """모든 목표의 신규 작업량을 주차별로 합산하여 검증한다."""

    # 입력 검증
    try:

        if not isinstance(request, PlannerRequest):
            raise TypeError("PlannerRequest가 필요합니다.")

        if not is_valid_user_id(user_id):
            raise ValueError("유효하지 않은 사용자입니다.")

        _check_buffer_percent(buffer_percent)

        request = PlannerRequest.model_validate(
            request.model_dump()
        )

    except (TypeError, ValueError):

        return _error(
            AgentErrorCode.INVALID_USER_CONTEXT
        )

    # 초안 검증
    try:

        if not isinstance(draft, PlannerDraftResponse):
            raise TypeError("PlannerDraftResponse가 필요합니다.")

        draft = PlannerDraftResponse.model_validate(
            draft.model_dump()
        )

        validate_planner_draft(request, draft)

    except (TypeError, ValueError):

        return _error(
            AgentErrorCode.INVALID_LLM_RESPONSE
        )

    # 허용된 모든 주차를 0분으로 초기화한다.
    proposed_by_week = {
        week.isoformat(): 0
        for week in request.allowed_week_starts
    }

    # 복수 목표의 작업량도 함께 합산한다.
    for plan in draft.plans:

        for task in plan.tasks:

            week = task.week_start.isoformat()

            proposed_by_week[week] += task.est_minutes

    # 기존 Tool Calling 실행 구조를 활용한다.
    registry = create_planner_capacity_registry(
        request,
        user_id=user_id,
        buffer_percent=buffer_percent,
    )

    executor = ToolExecutor(registry)

    weekly_results = []

    for week, proposed_minutes in proposed_by_week.items():

        call = ToolCall(
            call_id=f"planner-capacity-{week}",
            name="validate_schedule",
            arguments={
                "week_start": week,
                "proposed_minutes": proposed_minutes,
            },
        )

        tool_result = executor.execute(
            call,
            user_id=user_id,
        )

        if tool_result.status != "success":

            if tool_result.error is not None:

                return ErrorResponse(
                    code=tool_result.error.code,
                    message=tool_result.error.message,
                )

            return _error(
                AgentErrorCode.TOOL_EXECUTION_ERROR
            )

        # 도구 출력 형식도 별도로 검증한다.
        try:

            result = WeeklyCapacityResult.model_validate(
                tool_result.data
            )

            context = next(
                item
                for item in request.weekly_context
                if item.week_start.isoformat() == week
            )

            if (
                result.week_start != week
                or result.proposed_minutes != proposed_minutes
                or result.existing_remaining_minutes
                != context.remaining_minutes
                or result.available_minutes
                != context.available_minutes
                or result.availability_confirmed
                != context.availability_confirmed
                or result.remaining_minutes
                != context.remaining_minutes + proposed_minutes
            ):
                raise ValueError(
                    "시간 검증 결과가 입력과 일치하지 않습니다."
                )

        except (TypeError, ValueError):

            return _error(
                AgentErrorCode.INVALID_TOOL_RESULT
            )

        weekly_results.append(result)

    return CapacityCheckedDraft(
        draft=draft,
        weekly_results=weekly_results,
    )
