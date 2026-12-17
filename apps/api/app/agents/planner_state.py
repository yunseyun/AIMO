
"""Planner의 대화 맥락과 미저장 계획 상태 관리."""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from .goal_draft import build_goal_draft
from .goal_schemas import GoalSettingState

from .planner_schemas import (
    PlannerRequest,
    WeeklyPlanningContext,
    validate_planner_draft,
)

from .planner_adjustment import PlannerAdjustmentResult

from .schemas import (
    AgentBaseModel,
    MessageResponse,
    NonEmptyString,
)


# ==================================================
# 1. 서버가 전달하는 계획 생성 맥락
# ==================================================

class PlannerTurnInput(AgentBaseModel):
    """목표 정보와 분리된 학기 및 주차별 계획 맥락."""

    semester_start: date

    semester_end: date

    horizon_weeks: Literal[1, 2] = 2

    buffer_percent: int = Field(default=20, ge=0, le=100)

    weekly_context: list[WeeklyPlanningContext]

    preferences: list[NonEmptyString] = Field(
        default_factory=list
    )


# ==================================================
# 2. Coach의 목표를 Planner 입력으로 변환
# ==================================================

def build_planner_request(
    state: GoalSettingState,
    planning_input: PlannerTurnInput,
    *,
    reference_date: date,
) -> PlannerRequest:

    if not isinstance(
        planning_input,
        PlannerTurnInput,
    ):
        raise TypeError(
            "PlannerTurnInput이 필요합니다."
        )

    # 기존 B2-03의 목표 초안 생성 기능을 재사용한다.
    goal_response = build_goal_draft(state)

    return PlannerRequest(
        goals=goal_response.drafts,

        reference_date=reference_date,

        **planning_input.model_dump(),
    )


# ==================================================
# 3. 미저장 계획 상태
# ==================================================

class PendingPlannerPlan(AgentBaseModel):
    """대화 중 생성한 검토 대기 계획."""

    request: PlannerRequest

    result: PlannerAdjustmentResult

    @model_validator(mode="after")
    def validate_pending_plan(self):

        validate_planner_draft(
            self.request,
            self.result.initial.draft,
        )

        validate_planner_draft(
            self.request,
            self.result.final.draft,
        )

        expected_weeks = [
            week.isoformat()
            for week in self.request.allowed_week_starts
        ]

        for checked in (
            self.result.initial,
            self.result.final,
        ):

            actual_weeks = [
                result.week_start
                for result in checked.weekly_results
            ]

            if actual_weeks != expected_weeks:

                raise ValueError(
                    "계획의 검증 주차가 일치하지 않습니다."
                )

        return self

    def to_payload(self) -> dict:
        """내부 구조화 결과에 판단용 속성을 추가한다."""

        payload = self.result.model_dump(
            mode="json"
        )

        payload["ready_for_plan_confirmation"] = (
            self.result.ready_for_plan_confirmation
        )

        payload["confirmation_requirements"] = (
            self.result.confirmation_requirements
        )

        payload["requires_buffer_notice"] = (
            self.result.requires_buffer_notice
        )

        return payload


# ==================================================
# 4. 채팅 응답 생성
# ==================================================

def render_planner_result(
    pending: PendingPlannerPlan,
) -> MessageResponse:
    """검증된 계획 데이터를 기존 채팅 응답 형식으로 변환."""

    result = pending.result

    checked = result.final

    goals = {
        goal.candidate_id: goal
        for goal in pending.request.goals
    }

    initial_plans = {
        plan.candidate_id: plan
        for plan in result.initial.draft.plans
    }

    lines = [
        "[주차별 시간 검증 데이터]",
        "아직 저장하지 않은 로드맵 초안이에요.",
    ]

    # ------------------------------------------
    # 1. 목표별 로드맵 및 주간 작업
    # ------------------------------------------

    for plan in checked.draft.plans:

        goal = goals[plan.candidate_id]

        lines.extend([
            "",
            f"## 목표: {goal.title}",
            f"완료 기준: {goal.completion_criteria}",
            f"기한: {goal.deadline or '미정'}",
            "",
            "월별 중간 결과물",
        ])

        for milestone in plan.milestones:

            lines.append(
                f"- {milestone.month_index}개월 차: "
                f"{milestone.title}"
            )

            lines.append(
                f"  완료 기준: "
                f"{milestone.completion_criteria}"
            )

        lines.extend([
            "",
            "가까운 주간 작업",
        ])

        if not plan.tasks:

            lines.append(
                "- 현재 배정된 신규 작업이 없어요."
            )

        for task in sorted(
            plan.tasks,
            key=lambda item: item.week_start,
        ):

            lines.append(
                f"- {task.week_start.isoformat()} 주: "
                f"{task.title} ({task.est_minutes}분)"
            )

            lines.append(
                f"  완료 기준: {task.done_criteria}"
            )

        # 조정 과정에서 작업이 변경되었다면
        # 최초 작업도 함께 확인할 수 있도록 표시한다.
        before = initial_plans[plan.candidate_id]

        if before.tasks != plan.tasks:

            lines.append("조정 전 신규 작업:")

            for task in before.tasks:

                lines.append(
                    f"- {task.week_start.isoformat()} 주: "
                    f"{task.title} ({task.est_minutes}분)"
                )

    # ------------------------------------------
    # 2. 실제 시간 검증 결과
    # ------------------------------------------

    lines.extend([
        "",
        "## 주차별 시간 검증",
    ])

    status_labels = {
        "within": "기본 배정 한도 이내",
        "using_buffer": "여유 시간 사용",
        "needs_adjustment": "시간 초과",
        None: "가용 시간 확인 필요",
    }


    for week in checked.weekly_results:

        if week.available_minutes is None:

            available = "미입력"

        elif week.availability_confirmed is not True:

            available = (
                f"{week.available_minutes}분 (미확정)"
            )

        else:

            available = f"{week.available_minutes}분"

        # 미확정 가용 시간을 기준으로 계산한 결과는
        # 확정된 검증 결과와 구분한다.
        status_prefix = (
            "잠정 상태"
            if (
                week.available_minutes is not None
                and week.availability_confirmed is not True
            )
            else "상태"
        )


        lines.extend([
            "",
            f"- {week.week_start} 주",
            f"  가용 시간: {available}",
            f"  기존 작업량: "
            f"{week.existing_remaining_minutes}분",
            f"  신규 작업량: "
            f"{week.proposed_minutes}분",
            f"  전체 작업량: "
            f"{week.remaining_minutes}분",
            f"  {status_prefix}: "
            f"{status_labels[week.load_status]}",
        ])

        if week.availability_confirmed is not True:

            lines.append(
                "  가용 시간을 먼저 확인해야 해요."
            )

        if week.over_available_minutes:

            lines.append(
                f"  초과 시간: "
                f"{week.over_available_minutes}분"
            )

    # ------------------------------------------
    # 3. 조정 결과 설명
    # ------------------------------------------

    if result.adjustment_status == "adjusted":

        lines.extend([
            "",
            "시간 초과가 발생하여 신규 작업을 "
            "조정하고 다시 검증했어요.",
        ])

    elif result.adjustment_status == "unresolved":

        issue_messages = {
            "existing_load_exceeds_availability":
                "기존 작업만으로도 시간이 부족해요. "
                "기존 계획에 대한 별도 조정이 필요해요.",

            "adjustment_failed":
                "유효한 작업 조정안을 생성하지 못했어요.",

            "adjustment_api_error":
                "AI 호출 오류로 조정하지 못했어요.",

            "capacity_check_failed":
                "조정안의 시간 검증을 완료하지 못했어요.",
        }

        lines.extend([
            "",
            issue_messages.get(
                result.issue,
                "아직 시간 초과 문제가 해결되지 않았어요.",
            ),
        ])

    # ------------------------------------------
    # 4. 사용자 확인 필요 사항
    # ------------------------------------------

    # LLM이 생성한 notes는 시간 검증 이전의 정보이므로
    # 검증된 최종 채팅 응답에 직접 출력하지 않는다.
    # 원본 notes는 구조화된 초안에 보존한다.


    # 가용 시간이 미확정인 경우 관련 제안은
    # 가용 시간 확인 과정에서 함께 검토한다.
    if result.availability_confirmation_items:

        lines.extend([
            "",
            "가용 시간 확인 시 함께 검토할 제안:",
        ])

        for item in result.availability_confirmation_items:

            lines.append(
                f"- {item.description}"
            )

        lines.append(
            "가용 시간은 아직 변경하지 않았어요."
        )

    # 목표 및 기존 작업 등의 별도 변경 제안
    if result.separate_change_items:

        lines.extend([
            "",
            "별도로 확인할 변경 제안:",
        ])

        for item in result.separate_change_items:

            lines.append(
                f"- {item.description}"
            )

        lines.append(
            "위 변경 제안은 아직 적용하지 않았어요."
        )



    if result.fallback_used:

        lines.extend([
            "",
            "AI가 가용 시간에 맞는 조정안을 "
            "만들지 못해 시스템이 대체 초안을 생성했어요.",

            "우선순위와 작업 순서를 고려해 "
            "시간 내에 배정할 수 있는 신규 작업만 남겼어요.",

            "나머지 신규 작업은 보류했어요. "
            "기존에 저장된 작업은 변경하지 않았어요.",
        ])



    if result.requires_buffer_notice:

        lines.extend([
            "",
            "일부 주차는 기본 여유 시간을 사용해요.",
        ])

        if any(
            week.load_status == "using_buffer"
            and week.availability_confirmed is not True
            for week in checked.weekly_results
        ):

            lines.append(
                "미확정 가용 시간을 기준으로 계산한 "
                "여유 시간 사용 여부는 잠정적이에요."
            )


    if result.ready_for_plan_confirmation:

        lines.extend([
            "",
            "시간 총량 검증을 통과한 초안이에요. "
            "계획 내용을 검토해 주세요.",
        ])

    else:

        lines.extend([
            "",
            "계획을 확인하기 전에 가용 시간 또는 "
            "남은 시간 초과 문제를 확인해야 해요.",
        ])

    lines.extend([
        "",
        "목표와 계획은 아직 실제로 저장되지 않았어요.",
    ])

    return MessageResponse(
        content="\n".join(lines)
    )
