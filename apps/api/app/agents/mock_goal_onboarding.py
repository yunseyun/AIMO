"""외부 LLM 없이 프론트 연동용 목표 카드 흐름을 확인하는 제한적 Mock.
자유 문장 이해를 모사하지 않는다. 실제 사용자가 명시한 필드만 수집한다.
"""
import json
import re
from datetime import date
from app.agents.goal_schemas import (GoalCandidate, GoalSettingState, GoalDraftResponse,
    GoalQuestionResponse, GoalClarificationResponse, GoalCorrection)


class MockGoalOnboardingLLM:
    def generate(self, messages: list[dict[str, str]]) -> str:
        payload = json.loads(messages[1]["content"])
        message = payload["user_message"].strip()
        if "previous_state" not in payload:  # Router 호출
            if message in ("계획 만들어줘", "계획 다시 생성", "로드맵 만들어줘"):
                route = "planner"
            elif message in ("이대로 확정할게", "확정할게") and payload.get("has_pending_plan"):
                route = "planner_approval"
            elif re.match(r"^(목표|완료 기준|기한)\s*[:：]", message) or payload.get("previous_question"):
                route = "goal"
            else:
                route = "general"
            return json.dumps({"route": route})
        state = GoalSettingState.model_validate_json(json.dumps(payload["previous_state"]))
        previous = payload.get("previous_question") or {}
        target = previous.get("candidate_id")
        if len(state.candidates) > 1 and not target:
            return GoalClarificationResponse(content="수정할 목표 번호를 알려 주세요.", state=state).model_dump_json()
        candidate = next((c for c in state.candidates if c.candidate_id==target), None) or (state.candidates[0] if state.candidates else GoalCandidate(candidate_id="mock-goal-1"))
        match = re.fullmatch(r"(목표|완료 기준|기한)\s*[:：]\s*(.+)", message)
        mapping = {"목표": "title", "완료 기준": "completion_criteria", "기한": "deadline"}
        corrections = []
        if match:
            field, value = mapping[match[1]], match[2].strip()
        else:
            previous = payload.get("previous_question") or {}
            field, value = previous.get("field"), message
        if field in ("title", "completion_criteria", "deadline") and value:
            update = {field: value}
            if field == "deadline":
                try:
                    parsed = None if value == "미정" else date.fromisoformat(value)
                    if parsed is not None and parsed < date.fromisoformat(payload["reference_date"]):
                        raise ValueError("past deadline")
                except ValueError:
                    return GoalClarificationResponse(content="기한은 YYYY-MM-DD 또는 미정으로 입력해 주세요.", state=state).model_dump_json()
                update = {"deadline": parsed, "deadline_status": "specified" if parsed else "undecided"}
            old = getattr(candidate, field)
            changed = (old != update[field] or (field == "deadline" and candidate.deadline_status != update["deadline_status"]))
            answered = candidate.deadline_status != "unanswered" if field == "deadline" else old is not None
            if answered and changed:
                corrections.append(GoalCorrection(candidate_id=candidate.candidate_id, field=field, evidence=message))
            candidate = GoalCandidate.model_validate({**candidate.model_dump(), **update})
        state = GoalSettingState(candidates=[candidate if c.candidate_id==candidate.candidate_id else c for c in state.candidates] or [candidate])
        missing = candidate.required_missing_fields()
        if missing:
            return GoalQuestionResponse(content="필수 정보를 알려 주세요.", state=state,
                candidate_id=candidate.candidate_id, field=missing[0], corrections=corrections).model_dump_json()
        draft = GoalDraftResponse.from_state(state, content="목표 초안")
        return draft.model_copy(update={"corrections": corrections}).model_dump_json()


class MockPlannerOnboardingLLM:
    def generate(self, messages: list[dict[str, str]]) -> str:
        payload = json.loads(messages[1]["content"])
        if "goals" not in payload or "weekly_limits" not in payload:
            # 조정 전용 요청은 기존 Python fallback이 처리한다.
            return '{}'
        plans = []
        budgets = {w["week_start"]: w["preferred_new_minutes"] or 0 for w in payload["weekly_limits"]}
        ends = {g["candidate_id"]: g["planning_end"] for g in payload["goal_limits"]}
        from app.agents.learner import duration_for
        for goal in payload["goals"]:
            minutes = duration_for(payload.get("preferences", []), goal["title"]) or 30
            tasks = []
            for week in payload["weekly_limits"]:
                start = week["week_start"]
                if start <= ends[goal["candidate_id"]] and week["availability_confirmed"] and budgets[start] >= minutes:
                    tasks.append({"title": "목표의 첫 실행 단계 정리", "est_minutes": minutes,
                                  "done_criteria": "첫 실행 단계 1개 정리", "milestone_index": 0, "week_start": start})
                    budgets[start] -= minutes
                    break
            plans.append({"candidate_id": goal["candidate_id"], "milestones": [{"title": "목표 달성 준비",
                "month_index": 1, "completion_criteria": "실행 단계 정리"}], "tasks": tasks})
        return json.dumps({"type": "planner_draft", "plans": plans, "confirmation_items": [],
                           "notes": ["Mock 테스트용 계획 예시입니다."]}, ensure_ascii=False)
