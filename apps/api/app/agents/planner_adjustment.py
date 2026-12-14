
"""Planner의 신규 작업 조정 및 사용자 확인 상태 관리."""

import logging

from typing import Callable, Literal

from openai import APIError
from pydantic import Field

import json

from .llm_client import LLMError

from .schemas import (
    AgentBaseModel,
    NonEmptyString,
    ErrorResponse,
)

from .planner_schemas import (
    PlannerRequest,
    PlannerDraftResponse,
    GoalPlanDraft,
    TaskDraft,
    ConfirmationItem,
    validate_planner_draft,
)

from .prompts.planner_adjustment import (
    allowed_new_minutes,
    build_adjustment_messages,
)

from .tools.planner_capacity import (
    CapacityCheckedDraft,
    check_draft_capacity,
)


logger = logging.getLogger(__name__)


# ==================================================
# 1. LLM 조정 응답 스키마
# ==================================================

class AdjustedGoalTasks(AgentBaseModel):
    """하나의 목표에 대해 조정된 신규 작업 목록."""

    candidate_id: NonEmptyString

    tasks: list[TaskDraft]


class TaskAdjustmentResponse(AgentBaseModel):
    """LLM이 반환하는 신규 작업 조정 결과."""

    type: Literal["task_adjustment"]

    plans: list[AdjustedGoalTasks] = Field(
        min_length=1
    )


# ==================================================
# 2. 최종 조정 결과 스키마
# ==================================================

class PlannerAdjustmentResult(AgentBaseModel):
    """최초 계획 및 조정된 계획의 시간 검증 결과."""

    type: Literal["planner_result"] = "planner_result"

    initial: CapacityCheckedDraft

    final: CapacityCheckedDraft

    adjustment_status: Literal[
        "not_needed",
        "adjusted",
        "unresolved",
    ]

    adjustment_attempts: int = Field(
        ge=0,
        le=2,
    )

    # LLM 조정 실패 후 Python 대체 조정 사용 여부
    fallback_used: bool = False

    issue: Literal[
        "existing_load_exceeds_availability",
        "adjustment_failed",
        "adjustment_api_error",
        "capacity_check_failed",
    ] | None = None

    # 실제 저장 및 승인 상태와 혼동하지 않는다.
    stored: Literal[False] = False

    plan_status: Literal["pending"] = "pending"

    @property
    def ready_for_plan_confirmation(self) -> bool:
        """시간 검증 관점에서 계획 확인을 요청할 수 있는지."""

        return (
            not self.final.requires_adjustment
            and not self.final.requires_availability_confirmation
        )


    @property
    def separate_change_items(self) -> list[ConfirmationItem]:
        """가용 시간 확인과 별도로 검토할 변경 제안."""

        return [
            item
            for item in self.final.draft.confirmation_items
            if (
                item.kind != "availability"
                or not self.final.requires_availability_confirmation
            )
        ]

    @property
    def availability_confirmation_items(
        self,
    ) -> list[ConfirmationItem]:
        """가용 시간 확인 과정에서 함께 검토할 제안."""

        if not self.final.requires_availability_confirmation:
            return []

        return [
            item
            for item in self.final.draft.confirmation_items
            if item.kind == "availability"
        ]

    @property
    def confirmation_requirements(self) -> list[str]:
        """서버가 판단한 사용자 확인 필요 항목."""

        requirements = ["plan_confirmation"]

        if self.final.requires_availability_confirmation:
            requirements.append(
                "availability_confirmation"
            )

        if self.separate_change_items:
            requirements.append(
                "separate_change_confirmation"
            )

        return requirements


    @property
    def requires_buffer_notice(self) -> bool:

        return self.final.uses_buffer


# ==================================================
# 3. 신규 작업만 교체하여 초안 구성
# ==================================================

def build_adjusted_draft(
    request: PlannerRequest,
    original: PlannerDraftResponse,
    adjustment: TaskAdjustmentResponse,
) -> PlannerDraftResponse:
    """기존 마일스톤과 확인 항목을 보존하고 신규 작업만 교체."""

    original_ids = {
        plan.candidate_id
        for plan in original.plans
    }

    adjusted_ids = [
        plan.candidate_id
        for plan in adjustment.plans
    ]

    if (
        len(adjusted_ids) != len(set(adjusted_ids))
        or set(adjusted_ids) != original_ids
    ):
        raise ValueError(
            "조정 대상 목표가 최초 계획과 일치하지 않습니다."
        )

    tasks_by_goal = {
        plan.candidate_id: plan.tasks
        for plan in adjustment.plans
    }

    plans = [
        GoalPlanDraft(
            candidate_id=plan.candidate_id,

            milestones=plan.milestones,

            tasks=tasks_by_goal[plan.candidate_id],
        )
        for plan in original.plans
    ]

    draft = PlannerDraftResponse(
        type="planner_draft",

        plans=plans,

        confirmation_items=original.confirmation_items,

        # 최초 계획 설명에는 조정 전 정보가 포함될 수 있다.
        # 최종 설명은 재검증 결과를 바탕으로 생성한다.
        notes=[],
    )

    return validate_planner_draft(
        request,
        draft,
    )


# ==================================================
# 4. 조정 결과의 시간 제한 검증
# ==================================================

def validate_adjustment_capacity(
    initial: CapacityCheckedDraft,
    adjusted: CapacityCheckedDraft,
) -> None:
    """조정 과정에서 허용된 신규 작업량을 지켰는지 검증."""

    limits = {
        result.week_start: allowed_new_minutes(result)
        for result in initial.weekly_results
    }

    for result in adjusted.weekly_results:

        limit = limits[result.week_start]

        if result.proposed_minutes > limit:

            raise ValueError(
                "조정된 작업량이 허용 범위를 초과했습니다."
            )


# ==================================================
# 5. 조정 결과 생성 보조 함수
# ==================================================


def _build_result(
    initial: CapacityCheckedDraft,
    final: CapacityCheckedDraft,
    *,
    status: Literal[
        "not_needed",
        "adjusted",
        "unresolved",
    ],
    attempts: int,
    issue: Literal[
        "existing_load_exceeds_availability",
        "adjustment_failed",
        "adjustment_api_error",
        "capacity_check_failed",
    ] | None = None,
    fallback_used: bool = False,
) -> PlannerAdjustmentResult:

    return PlannerAdjustmentResult(
        initial=initial,
        final=final,
        adjustment_status=status,
        adjustment_attempts=attempts,
        issue=issue,
        fallback_used=fallback_used,
    )



# ==================================================
# Python 기반 대체 조정 기능
# ==================================================

def _fallback_priority_rank(
    priority: str | None,
) -> int:
    """명시된 목표 우선순위를 정렬용 값으로 변환."""

    value = (priority or "").strip().lower()

    if value in {
        "높음",
        "상",
        "high",
    }:
        return 0

    if value in {
        "낮음",
        "하",
        "low",
    }:
        return 2

    # 보통, 미입력, 기타 표현은 중간 순서로 처리한다.
    # 사용자의 실제 우선순위 값은 변경하지 않는다.
    return 1


def build_fallback_adjustment(
    request: PlannerRequest,
    initial: CapacityCheckedDraft,
) -> TaskAdjustmentResponse:
    """
    최초 신규 작업 중 시간 한도 내에 배정할 수 있는
    작업만 선택하는 보수적인 대체 조정안.
    """

    goals = {
        goal.candidate_id: goal
        for goal in request.goals
    }

    # 주차별 최대 신규 작업 허용량
    max_limits = {
        result.week_start: allowed_new_minutes(result)
        for result in initial.weekly_results
    }

    # 기본 여유 시간을 확보하는 권장 신규 작업량
    preferred_limits = {
        result.week_start: (
            max_limits[result.week_start]
            if result.usable_minutes is None
            else max(
                0,
                min(
                    max_limits[result.week_start],
                    result.usable_minutes
                    - result.existing_remaining_minutes,
                ),
            )
        )
        for result in initial.weekly_results
    }

    # 모든 목표가 동일한 주차별 시간을 공유한다.
    used_minutes = {
        week_start: 0
        for week_start in max_limits
    }

    selected_tasks = {
        plan.candidate_id: []
        for plan in initial.draft.plans
    }

    # 우선순위가 높은 목표부터 검토한다.
    # 동일 순위에서는 기한이 가까운 목표를 먼저 고려한다.
    ordered_plans = sorted(
        initial.draft.plans,
        key=lambda plan: (
            _fallback_priority_rank(
                goals[plan.candidate_id].priority
            ),
            request.planning_end(
                goals[plan.candidate_id]
            ),
        ),
    )

    for plan in ordered_plans:

        # 주차 순서대로 검토한다.
        # 같은 주차의 기존 작업 순서는 유지한다.
        ordered_tasks = sorted(
            plan.tasks,
            key=lambda task: task.week_start,
        )

        for task in ordered_tasks:

            week_start = task.week_start.isoformat()

            proposed_total = (
                used_minutes[week_start]
                + task.est_minutes
            )

            # 1. 기본 여유 시간을 확보할 수 있는 경우
            within_preferred = (
                proposed_total
                <= preferred_limits[week_start]
            )

            # 2. 권장 한도 안에서 첫 작업조차 배정하기 어려우면
            # 실제 최대 한도 내에서 여유 시간 사용을 허용한다.
            first_task_within_max = (
                used_minutes[week_start] == 0
                and proposed_total <= max_limits[week_start]
            )

            if not (
                within_preferred
                or first_task_within_max
            ):
                # 앞선 작업을 보류했을 때
                # 같은 목표의 후속 작업도 보수적으로 보류한다.
                break

            # 기존 작업의 제목, 시간, 완료 기준,
            # 마일스톤 참조 및 주차를 그대로 유지한다.
            selected_tasks[plan.candidate_id].append(
                task
            )

            used_minutes[week_start] += (
                task.est_minutes
            )

    # 일부 목표의 작업이 비어 있어도 목표 자체는 유지한다.
    return TaskAdjustmentResponse(
        type="task_adjustment",

        plans=[
            AdjustedGoalTasks(
                candidate_id=plan.candidate_id,
                tasks=selected_tasks[
                    plan.candidate_id
                ],
            )
            for plan in initial.draft.plans
        ],
    )


ADJUSTMENT_RETRY_INSTRUCTION = (
    "\n\n# 조정안 재검증\n"
    "이전 조정 결과가 서버 검증을 통과하지 못했다. "
    "모든 candidate_id를 정확히 유지한다. "
    "허용 주차와 마일스톤 참조 범위를 확인한다. "
    "previous_attempt_capacity_violations가 있다면 "
    "직전 조정안의 주차별 초과량을 반드시 확인한다. "
    "모든 목표의 작업 시간을 주차별로 합산하여 "
    "max_new_minutes 이하로 줄인다. "
    "필요하다면 일부 신규 작업을 제거한다. "
    "작업 배정이 불가능하면 tasks를 빈 배열로 반환한다. "
    "가용 시간이 미확정인 주의 작업량을 늘리지 않는다. "
    "JSON Schema에 맞는 JSON 객체 하나만 반환한다."
)



# ==================================================
# 6. 계획 조정 실행
# ==================================================

def adjust_checked_draft(
    request: PlannerRequest,
    initial: CapacityCheckedDraft,
    *,
    user_id: str,
    generate: Callable[[list[dict[str, str]]], str],
) -> PlannerAdjustmentResult:
    """시간 초과가 발견된 신규 계획을 조정하고 다시 검증."""

    # ------------------------------------------
    # 1. 조정이 필요하지 않은 경우
    # ------------------------------------------

    if not initial.requires_adjustment:

        return _build_result(
            initial,
            initial,
            status="not_needed",
            attempts=0,
        )

    # ------------------------------------------
    # 2. 신규 작업 조정으로 해결할 수 있는지 판단
    # ------------------------------------------

    actionable = any(
        result.load_status == "needs_adjustment"
        and result.proposed_minutes > 0

        for result in initial.weekly_results
    )

    # 기존 작업만으로 시간이 초과된 경우
    # 불필요한 LLM 호출을 하지 않는다.
    if not actionable:

        return _build_result(
            initial,
            initial,
            status="unresolved",
            attempts=0,
            issue="existing_load_exceeds_availability",
        )

    # ------------------------------------------
    # 3. 조정 프롬프트 생성
    # ------------------------------------------

    messages = build_adjustment_messages(
        request,
        initial,
        TaskAdjustmentResponse.model_json_schema(),
    )

    # ------------------------------------------
    # 4. 조정안 생성 및 검증
    # ------------------------------------------

    retry_feedback = []

    for attempt in range(2):

        call_messages = [
            dict(message)
            for message in messages
        ]


        if attempt:

            call_messages[0]["content"] += (
                ADJUSTMENT_RETRY_INSTRUCTION
            )

            if retry_feedback:

                payload = json.loads(
                    call_messages[1]["content"]
                )

                payload[
                    "previous_attempt_capacity_violations"
                ] = retry_feedback

                call_messages[1]["content"] = json.dumps(
                    payload,
                    ensure_ascii=False,
                    allow_nan=False,
                )


        try:
            retry_feedback = []

            raw = generate(call_messages)

            adjustment = (
                TaskAdjustmentResponse.model_validate_json(
                    raw
                )
            )

            adjusted_draft = build_adjusted_draft(
                request,
                initial.draft,
                adjustment,
            )

            # 변경된 전체 작업량을 Tool로 다시 검증한다.
            checked = check_draft_capacity(
                request,
                adjusted_draft,
                user_id=user_id,
            )

            if isinstance(checked, ErrorResponse):

                return _build_result(
                    initial,
                    initial,
                    status="unresolved",
                    attempts=attempt + 1,
                    issue="capacity_check_failed",
                )


            # 이전 검증 결과에서 주차별 허용량을 가져온다.
            limits = {
                item.week_start: allowed_new_minutes(item)
                for item in initial.weekly_results
            }

            # 조정안의 시간 초과 정보를 재시도용으로 구성한다.
            retry_feedback = [
                {
                    "week_start": item.week_start,

                    "previous_proposed_minutes": (
                        item.proposed_minutes
                    ),

                    "max_new_minutes": (
                        limits[item.week_start]
                    ),

                    "excess_minutes": (
                        item.proposed_minutes
                        - limits[item.week_start]
                    ),
                }

                for item in checked.weekly_results

                if (
                    item.proposed_minutes
                    > limits[item.week_start]
                )
            ]


            validate_adjustment_capacity(
                initial,
                checked,
            )

            # 신규 작업이 모두 허용 한도 이내더라도
            # 기존 작업만으로 과부하가 남을 수 있다.
            if checked.requires_adjustment:

                return _build_result(
                    initial,
                    checked,
                    status="unresolved",
                    attempts=attempt + 1,
                    issue="existing_load_exceeds_availability",
                )

                        # 신규 작업을 전부 제거한 조정안은
            # 실행 가능한 주간 계획으로 확정하지 않는다.
            if not any(
                plan.tasks
                for plan in checked.draft.plans
            ):

                raise ValueError(
                    "실행 가능한 신규 작업이 없습니다."
                )

            return _build_result(
                initial,
                checked,
                status="adjusted",
                attempts=attempt + 1,
            )

        except (ValueError, TypeError) as error:

            # 실제 사용자 정보나 모델 응답은 로그에 남기지 않는다.
            logger.debug(
                "planner_adjustment_validation "
                "attempt=%s error=%s "
                "capacity_violation_count=%s",
                attempt + 1,
                type(error).__name__,
                len(retry_feedback),
            )

        except (LLMError, APIError):

            # 최초 계획을 잃지 않고 미해결 상태로 반환한다.
            return _build_result(
                initial,
                initial,
                status="unresolved",
                attempts=attempt + 1,
                issue="adjustment_api_error",
            )


    # ------------------------------------------
    # 5. LLM 조정 실패 시 Python 대체 조정
    # ------------------------------------------

    try:

        fallback = build_fallback_adjustment(
            request,
            initial,
        )

        # 배정 가능한 신규 작업이 하나도 없다면
        # 성공한 실행 계획으로 처리하지 않는다.
        if not any(
            plan.tasks
            for plan in fallback.plans
        ):

            return _build_result(
                initial,
                initial,
                status="unresolved",
                attempts=2,
                issue="adjustment_failed",
            )

        fallback_draft = build_adjusted_draft(
            request,
            initial.draft,
            fallback,
        )

        # 대체 조정안도 반드시 기존 Tool로 재검증한다.
        checked = check_draft_capacity(
            request,
            fallback_draft,
            user_id=user_id,
        )

        if isinstance(checked, ErrorResponse):

            return _build_result(
                initial,
                initial,
                status="unresolved",
                attempts=2,
                issue="capacity_check_failed",
            )

        validate_adjustment_capacity(
            initial,
            checked,
        )

        # 기존 작업만으로 과부하가 남는 경우
        if checked.requires_adjustment:

            return _build_result(
                initial,
                checked,
                status="unresolved",
                attempts=2,
                issue="existing_load_exceeds_availability",
                fallback_used=True,
            )

        logger.debug(
            "planner_adjustment_fallback_success"
        )

        return _build_result(
            initial,
            checked,
            status="adjusted",
            attempts=2,
            fallback_used=True,
        )

    except (ValueError, TypeError):

        logger.debug(
            "planner_adjustment_fallback_validation_failed"
        )

    # 대체 조정까지 실패한 경우 최초 계획을 보존한다.
    return _build_result(
        initial,
        initial,
        status="unresolved",
        attempts=2,
        issue="adjustment_failed",
    )
