
"""Planner 입력, 생성 초안 및 요청과의 일관성 검증."""

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, field_validator, model_validator

from .goal_schemas import GoalDraft, NonNegativeMinutes
from .schemas import AgentBaseModel, NonEmptyString


Title = Annotated[NonEmptyString, Field(max_length=200)]
PositiveMinutes = Annotated[int, Field(gt=0)]


# ==================================================
# 1. Planner 입력 데이터
# ==================================================

class WeeklyPlanningContext(AgentBaseModel):
    """특정 주차의 가용 시간 및 기존 작업 정보."""

    week_start: date
    available_minutes: NonNegativeMinutes | None
    availability_confirmed: bool | None
    remaining_minutes: NonNegativeMinutes

    existing_task_titles: list[NonEmptyString] = Field(
        default_factory=list
    )

    @field_validator("week_start")
    @classmethod
    def check_monday(cls, value: date) -> date:
        if value.weekday() != 0:
            raise ValueError("week_start는 월요일이어야 합니다.")
        return value

    @model_validator(mode="after")
    def check_availability(self):
        if (self.available_minutes is None) != (
            self.availability_confirmed is None
        ):
            raise ValueError(
                "가용 시간과 확인 상태가 일치해야 합니다."
            )
        return self


class PlannerRequest(AgentBaseModel):
    """로드맵 및 주간 작업 생성에 필요한 전체 입력."""

    goals: list[GoalDraft] = Field(min_length=1)

    semester_start: date
    semester_end: date
    reference_date: date

    horizon_weeks: Literal[1, 2] = 2

    # 서버 스냅샷의 정책. 독립 테스트 및 기존 저장 상태는 20% 기본값을 사용한다.
    buffer_percent: int = Field(default=20, ge=0, le=100)

    weekly_context: list[WeeklyPlanningContext]

    preferences: list[NonEmptyString] = Field(
        default_factory=list
    )

    @property
    def allowed_week_starts(self) -> list[date]:
        """계획을 생성할 수 있는 주차의 월요일 목록."""

        monday = self.reference_date - timedelta(
            days=self.reference_date.weekday()
        )

        return [
            monday + timedelta(weeks=i)
            for i in range(self.horizon_weeks)
            if monday + timedelta(weeks=i) <= self.semester_end
        ]

    def planning_end(self, goal: GoalDraft) -> date:
        """목표별 계획 종료일. 실제 목표 기한을 변경하지 않는다."""

        return min(
            goal.deadline or self.semester_end,
            self.semester_end
        )

    def max_month_index(self, goal: GoalDraft) -> int:
        """해당 목표에서 생성 가능한 최대 월 순서."""

        end = self.planning_end(goal)

        return (
            (end.year - self.reference_date.year) * 12
            + end.month
            - self.reference_date.month
            + 1
        )

    @model_validator(mode="after")
    def check_request(self):

        if not (
            self.semester_start
            <= self.reference_date
            <= self.semester_end
        ):
            raise ValueError(
                "기준 날짜는 유효한 학기 기간 안에 있어야 합니다."
            )

        ids = [goal.candidate_id for goal in self.goals]

        if len(ids) != len(set(ids)):
            raise ValueError("중복 목표 ID가 존재합니다.")

        if any(
            self.planning_end(goal) < self.reference_date
            for goal in self.goals
        ):
            raise ValueError(
                "이미 지난 목표 기한은 먼저 확인해야 합니다."
            )

        weeks = [
            week.week_start for week in self.weekly_context
        ]

        if (
            len(weeks) != len(set(weeks))
            or set(weeks) != set(self.allowed_week_starts)
        ):
            raise ValueError(
                "허용 주차마다 주간 맥락이 하나씩 필요합니다."
            )

        return self


# ==================================================
# 2. 월별 중간 결과물
# ==================================================

class MilestoneDraft(AgentBaseModel):
    """저장되지 않은 월별 중간 결과물 초안."""

    title: Title
    month_index: int = Field(ge=1)
    completion_criteria: NonEmptyString


# ==================================================
# 3. 주간 작업
# ==================================================

class TaskDraft(AgentBaseModel):
    """저장되지 않은 주간 실행 작업 초안."""

    title: Title
    est_minutes: PositiveMinutes
    done_criteria: NonEmptyString

    milestone_index: int = Field(ge=0)

    week_start: date

    _check_monday = field_validator("week_start")(
        WeeklyPlanningContext.check_monday
    )


# ==================================================
# 4. 목표별 계획 초안
# ==================================================

class GoalPlanDraft(AgentBaseModel):
    """목표 하나에 대한 마일스톤과 주간 작업."""

    candidate_id: NonEmptyString

    milestones: list[MilestoneDraft] = Field(min_length=1)

    tasks: list[TaskDraft]

    @model_validator(mode="after")
    def check_milestones(self):

        months = [
            item.month_index for item in self.milestones
        ]

        if months != sorted(months):
            raise ValueError(
                "마일스톤은 월 순서대로 정렬해야 합니다."
            )

        if any(
            task.milestone_index >= len(self.milestones)
            for task in self.tasks
        ):
            raise ValueError(
                "milestone_index가 배열 범위를 벗어났습니다."
            )

        return self


# ==================================================
# 5. 사용자 확인 필요 항목
# ==================================================

class ConfirmationItem(AgentBaseModel):
    """실제 적용 전에 사용자 확인이 필요한 제안."""

    kind: Literal[
        "goal_change",
        "existing_task_change",
        "availability",
    ]

    description: NonEmptyString


# ==================================================
# 6. Planner 응답
# ==================================================

class PlannerDraftResponse(AgentBaseModel):
    """모델이 생성한 전체 계획 초안. 아직 시간 검증 전이다."""

    type: Literal["planner_draft"]

    plans: list[GoalPlanDraft] = Field(min_length=1)

    confirmation_items: list[ConfirmationItem]

    notes: list[NonEmptyString]


class PlannerClarificationResponse(AgentBaseModel):
    """계획 생성에 필요한 추가 정보 확인."""

    type: Literal["planner_clarification"]

    content: NonEmptyString


PlannerResponse = Annotated[
    PlannerDraftResponse | PlannerClarificationResponse,
    Field(discriminator="type"),
]

PLANNER_RESPONSE_ADAPTER = TypeAdapter(PlannerResponse)


# ==================================================
# 7. 요청과 생성 결과 간의 일관성 검증
# ==================================================

def validate_planner_draft(
    request: PlannerRequest,
    draft: PlannerDraftResponse,
) -> PlannerDraftResponse:
    """생성된 초안을 실제 입력 목표 및 주차 범위와 대조한다."""

    goals = {
        goal.candidate_id: goal
        for goal in request.goals
    }

    ids = [
        plan.candidate_id
        for plan in draft.plans
    ]

    if (
        len(ids) != len(set(ids))
        or set(ids) != set(goals)
    ):
        raise ValueError(
            "초안의 목표 ID는 입력 목표와 정확히 일치해야 합니다."
        )

    weeks = {
        week.week_start: week
        for week in request.weekly_context
    }

    for plan in draft.plans:

        goal = goals[plan.candidate_id]

        if any(
            milestone.month_index
            > request.max_month_index(goal)
            for milestone in plan.milestones
        ):
            raise ValueError(
                "마일스톤이 계획 기간을 벗어났습니다."
            )

        for task in plan.tasks:

            if (
                task.week_start not in weeks
                or task.week_start > request.planning_end(goal)
            ):
                raise ValueError(
                    "작업이 허용된 주차 또는 목표 기간을 벗어났습니다."
                )

            if weeks[task.week_start].available_minutes == 0:
                raise ValueError(
                    "가용 시간이 0분인 주에는 작업을 배정할 수 없습니다."
                )

    return draft
