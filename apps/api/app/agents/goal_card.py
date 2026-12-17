"""검증된 Coach/Planner 결과를 B1 저장 계약과 카드 데이터로 변환."""
from uuid import uuid4
from app.agents.planner_state import PendingPlannerPlan, PlannerTurnInput
from app.agents.planner_schemas import WeeklyPlanningContext
from app.schemas.goal import GoalCreate
from app.schemas.goal_onboarding import GoalOnboardingDraft, GoalPlanningSnapshot
from app.schemas.conversation import UiBlock
from app.services.goal_onboarding_service import assess


def planning_input(snapshot: GoalPlanningSnapshot) -> PlannerTurnInput:
    return PlannerTurnInput(semester_start=snapshot.semester_start, semester_end=snapshot.semester_end,
        buffer_percent=snapshot.buffer_percent, preferences=snapshot.preferences,
        weekly_context=[WeeklyPlanningContext(**week.model_dump()) for week in snapshot.weeks])


def build_card(pending: PendingPlannerPlan, snapshot: GoalPlanningSnapshot) -> tuple[GoalOnboardingDraft, UiBlock]:
    request = pending.request
    if (request.semester_start != snapshot.semester_start or request.semester_end != snapshot.semester_end
        or request.reference_date != snapshot.reference_date or request.buffer_percent != snapshot.buffer_percent
        or request.weekly_context != planning_input(snapshot).weekly_context
        or request.preferences != snapshot.preferences):
        raise ValueError("계획의 학기 또는 주차별 맥락이 일치하지 않습니다.")
    by_id = {p.candidate_id: p for p in pending.result.final.draft.plans}
    goals = []
    for goal in request.goals:
        plan = by_id[goal.candidate_id]
        goals.append(GoalCreate.model_validate({**goal.goal_fields(),
            "milestones": [m.model_dump(mode="json") for m in plan.milestones],
            "tasks": [t.model_dump(mode="json") for t in plan.tasks]}))
    draft = GoalOnboardingDraft(draft_id=f"d-{uuid4().hex}", snapshot=snapshot, goals=goals,
        requires_separate_confirmation=bool(pending.result.final.draft.confirmation_items))
    weekly, reasons = assess(draft)
    block = UiBlock(type="goal_card", ref={"draft_id": draft.draft_id, "status": "pending",
        "semester_id": snapshot.semester_id, "goals": [g.model_dump(mode="json") for g in goals],
        "confirmable": not reasons, "confirmation_requirements": reasons,
        "weekly_load": weekly, "priorities": [g.priority for g in request.goals],
        "notes": pending.result.final.draft.notes,
        "change_suggestions": [item.model_dump(mode="json") for item in pending.result.final.draft.confirmation_items]})
    return draft, block
