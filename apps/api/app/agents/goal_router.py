
"""Main Agent의 목표 설정 및 계획 생성 의도 분류."""

import json
import logging
import re

from typing import Literal

from .goal_setting import GoalSettingLLM
from .goal_state import GoalConversationContext

from .prompts.goal_routing import (
    GOAL_ROUTING_PROMPT,
    PLANNER_ROUTING_PROMPT,
)

from .schemas import AgentBaseModel


logger = logging.getLogger(__name__)


GoalRoute = Literal[
    "general",
    "goal",
    "approval",
    "clarify",
    "planner",
    "planner_approval",
    "planner_reject",
]


PLANNER_ROUTES = {
    "planner",
    "planner_approval",
    "planner_reject",
}


class GoalRouteResponse(AgentBaseModel):

    route: GoalRoute


class GoalRouter:

    def __init__(self, llm: GoalSettingLLM):

        self.llm = llm

    def classify(
        self,
        message: str,
        context: GoalConversationContext,
        *,
        planner_enabled: bool = False,
    ) -> GoalRoute:

        payload = {
            "user_message": message,

            "state": context.state.model_dump(
                mode="json"
            ),

            "previous_question": (
                context.previous_question.model_dump(
                    mode="json"
                )
                if context.previous_question
                else None
            ),

            "has_pending_draft": (
                has_pending_draft(context)
            ),

            "clarification_history": [
                turn.model_dump(mode="json")
                for turn in context.clarification_history
            ],
        }

        instructions = GOAL_ROUTING_PROMPT

        # Planner가 연결된 경우에만
        # 신규 분류 규칙을 활성화한다.
        if planner_enabled:

            instructions += (
                "\n\n" + PLANNER_ROUTING_PROMPT
            )

            payload["has_pending_plan"] = (
                context.pending_plan is not None
            )

        raw = self.llm.generate([
            {
                "role": "developer",
                "content": instructions,
            },
            {
                "role": "user",
                "content": json.dumps(
                    payload,
                    ensure_ascii=False,
                ),
            },
        ])

        route = GoalRouteResponse.model_validate_json(
            raw
        ).route

        if (
            not planner_enabled
            and route in PLANNER_ROUTES
        ):
            raise ValueError(
                "Planner 기능이 활성화되지 않았습니다."
            )


        # 명확한 기존 조건 활용 요청이 clarify로
        # 잘못 분류된 경우에만 보완한다.
        if (
            planner_enabled
            and route == "clarify"
            and is_clear_existing_capacity_plan_request(
                message,
                context,
            )
        ):

            logger.debug(
                "goal_route_corrected "
                "from=clarify to=planner "
                "reason=existing_capacity_plan_request"
            )

            route = "planner"

        logger.debug("goal_route=%s", route)

        return route



def has_pending_draft(
    context: GoalConversationContext,
) -> bool:

    return (
        context.draft_presented

        and bool(context.state.candidates)

        and context.previous_question is None

        and all(
            not candidate.required_missing_fields()

            for candidate in context.state.candidates
        )
    )


def is_clear_existing_capacity_plan_request(
    message: str,
    context: GoalConversationContext,
) -> bool:
    """
    기존 가용 시간을 활용하는 명확한 계획 생성 요청인지
    보수적으로 판단한다.
    """

    candidates = context.state.candidates

    # 목표가 없거나 아직 구체화 중이면 보완하지 않는다.
    if not candidates:
        return False

    if context.previous_question is not None:
        return False

    if any(
        candidate.required_missing_fields()
        for candidate in candidates
    ):
        return False

    # 검토 중인 계획이 있다면 수정이나 재계획 요청일 수 있다.
    if context.pending_plan is not None:
        return False

    # 불필요한 공백과 문장 끝 문장부호만 정리한다.
    normalized = re.sub(
        r"\s+",
        " ",
        message.strip(),
    ).rstrip(".!?。 ")

    capacity_pattern = (
        r"(?:현재 가용 시간에 맞춰"
        r"|부족한 가용 시간을 고려해서"
        r"|가용 시간을 고려해서"
        r"|지금 가능한 시간 안에서)"
    )

    plan_pattern = (
        r"(?:월별 로드맵과 주간 계획"
        r"|로드맵과 주간 계획"
        r"|월별 로드맵"
        r"|주간 계획"
        r"|계획)"
    )

    action_pattern = (
        r"(?:을|를) "
        r"(?:만들어\s*줘(?:요)?"
        r"|생성해\s*줘(?:요)?"
        r"|생성해\s*주세요)"
    )

    # 목표가 하나인 경우
    if len(candidates) == 1:

        if re.fullmatch(
            capacity_pattern
            + r" (?:이 목표의 )?"
            + plan_pattern
            + action_pattern,
            normalized,
        ):
            return True

    # 전체 목표에 대한 명확한 요청
    if re.fullmatch(
        capacity_pattern
        + r" (?:모든 목표|전체 목표)의 "
        + plan_pattern
        + action_pattern,
        normalized,
    ):
        return True

    # 정확히 두 개의 목표가 존재하는 경우
    if len(candidates) == 2:

        if re.fullmatch(
            capacity_pattern
            + r" 두 목표의 "
            + plan_pattern
            + action_pattern,
            normalized,
        ):
            return True

    return False
