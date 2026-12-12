"""목표 설정 의도 분류. 도구 실행이나 저장을 하지 않는다."""

import json
import logging
from typing import Literal

from .goal_setting import GoalSettingLLM
from .goal_state import GoalConversationContext
from .prompts.goal_routing import GOAL_ROUTING_PROMPT
from .schemas import AgentBaseModel

logger = logging.getLogger(__name__)

GoalRoute = Literal["general", "goal", "approval", "clarify"]


class GoalRouteResponse(AgentBaseModel):
    route: GoalRoute


class GoalRouter:
    def __init__(self, llm: GoalSettingLLM):
        self.llm = llm

    def classify(self, message: str, context: GoalConversationContext) -> GoalRoute:
        payload = {
            "user_message": message,
            "state": context.state.model_dump(mode="json"),
            "previous_question": (context.previous_question.model_dump(mode="json")
                                  if context.previous_question else None),
            "has_pending_draft": has_pending_draft(context),
            "clarification_history": [turn.model_dump(mode="json") for turn in context.clarification_history],
        }
        raw = self.llm.generate([
            {"role": "developer", "content": GOAL_ROUTING_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ])
        route = GoalRouteResponse.model_validate_json(raw).route
        logger.debug("goal_route=%s", route)
        return route


def has_pending_draft(context: GoalConversationContext) -> bool:
    return context.draft_presented and bool(context.state.candidates) and context.previous_question is None and all(
        not candidate.required_missing_fields() for candidate in context.state.candidates
    )
