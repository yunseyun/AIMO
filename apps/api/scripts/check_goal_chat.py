"""B2-03 수동 실 API 점검. 가상의 입력만 사용하며 DB에 저장하지 않는다."""
import argparse
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# apps/api/scripts/ 에서 실행할 때 app 패키지를 찾는다.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.agent_llm import BazeAgentLLM
from app.agents.goal_router import GoalRouter
from app.agents.goal_setting import BazeGoalSettingLLM, GoalSettingService
from app.agents.goal_state import GoalConversationContext
from app.agents.orchestrator import AgentOrchestrator
from app.agents.schemas import ErrorResponse
from app.agents.tools import create_mock_registry


class CountedLLM:
    """목표 설정/분류 호출 횟수를 표시하고 세션 한도를 적용한다."""

    def __init__(self, limit: int):
        self.inner = BazeGoalSettingLLM()
        self.calls = 0
        self.limit = limit

    def generate(self, messages):
        from app.agents.llm_client import LLMError
        if self.calls >= self.limit:
            raise LLMError("수동 테스트 호출 한도에 도달했습니다.")
        self.calls += 1
        return self.inner.generate(messages)


class CountedAgentLLM:
    def __init__(self, budget: CountedLLM):
        self.inner = BazeAgentLLM()
        self.budget = budget

    def _take(self):
        from app.agents.llm_client import LLMError
        if self.budget.calls >= self.budget.limit:
            raise LLMError("수동 테스트 호출 한도에 도달했습니다.")
        self.budget.calls += 1

    def select(self, message, tools):
        self._take()
        return self.inner.select(message, tools)

    def summarize(self, message, results):
        self._take()
        return self.inner.summarize(message, results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="실제 BAZE 호출에 동의")
    parser.add_argument("--max-calls", type=int, default=20)
    parser.add_argument("--debug", action="store_true", help="분류와 검증 실패 유형 출력 (가상 입력 전용)")
    args = parser.parse_args()
    if not args.real:
        parser.error("실제 API 사용을 원하면 --real 옵션을 지정하세요.")
    if args.max_calls < 1:
        parser.error("--max-calls는 1 이상이어야 합니다.")

    if args.debug:
        for name in ("app.agents.goal_router", "app.agents.goal_setting"):
            log = logging.getLogger(name)
            log.setLevel(logging.DEBUG)
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("[DEBUG] %(message)s"))
            log.addHandler(handler)
            log.propagate = False

    llm = CountedLLM(args.max_calls)
    agent = AgentOrchestrator(
        llm=CountedAgentLLM(llm), registry=create_mock_registry(),
        goal_service=GoalSettingService(llm), goal_router=GoalRouter(llm),
    )
    context = GoalConversationContext()
    print("실제 BAZE 수동 점검 / 조회 도구는 Mock / DB 저장 없음")
    print("가상 입력만 사용하세요. /reset: 새 대화, /state: 상태, /quit: 종료")
    while llm.calls < llm.limit:
        try:
            message = input("\n사용자 > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message == "/quit":
            break
        if message == "/reset":
            context = GoalConversationContext()
            print("대화 상태 초기화 (호출 횟수 유지)")
            continue
        if message == "/state":
            print(json.dumps(context.model_dump(mode="json"), ensure_ascii=False, indent=2))
            continue
        if not message:
            continue
        before = llm.calls
        response, context = agent.run_turn(
            message, user_id="manual_test_user", context=context,
            reference_date=datetime.now(timezone(timedelta(hours=9))).date(),
        )
        if isinstance(response, ErrorResponse):
            print(f"오류 [{response.code}]: {response.message}")
        else:
            print(f"AIMO > {response.content}")
        print(f"호출 시도: 이번 턴 {llm.calls-before}회 / 누적 {llm.calls}/{llm.limit}회")
        print(f"후보 {len(context.state.candidates)}개 / 초안 표시: {context.draft_presented}")
        for c in context.state.candidates:
            print(f"- {c.candidate_id}: {c.title} | 기한={c.deadline} ({c.deadline_status}) | 필수 누락={c.required_missing_fields()}")
    print(f"\n종료: 총 API 호출 시도 {llm.calls}회")


if __name__ == "__main__":
    main()
