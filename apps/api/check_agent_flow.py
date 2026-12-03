
"""AIMO Agent 전체 실행 흐름 및 BAZE API 통합 테스트."""

import json
import re

from unittest.mock import Mock

from app.agents.agent_llm import BazeAgentLLM

from app.agents.orchestrator import AgentOrchestrator

from app.agents.schemas import (
    MessageResponse,
    ErrorResponse,
    ToolCall,
    ToolCallResponse,
)

from app.agents.tools import (
    ToolExecutor,
    create_mock_registry,
)


# ==================================================
# 1. 공통 테스트 설정
# ==================================================

TEST_USER_ID = "integration_test_user"

TEST_WEEK_START = "2026-11-30"


# ==================================================
# 2. 실제 BAZE 호출 과정 기록
# ==================================================

class TracedBazeAgentLLM(BazeAgentLLM):
    """실제 LLM을 호출하면서 Agent 실행 과정을 기록한다."""

    def __init__(self):

        self.select_count = 0

        self.summary_count = 0

        self.last_selection = None

        self.last_results = []

    def reset(self):

        self.select_count = 0

        self.summary_count = 0

        self.last_selection = None

        self.last_results = []

    # ----------------------------------------------
    # 첫 번째 LLM 호출 기록
    # ----------------------------------------------

    def select(self, message, tools):

        self.select_count += 1

        print("\n[LLM 1차 호출]")

        print("사용자 메시지:", message)

        print(
            "사용 가능 도구:",
            [tool["name"] for tool in tools],
        )

        response = super().select(
            message,
            tools,
        )

        self.last_selection = response

        print("\n[LLM 1차 응답]")

        print(
            json.dumps(
                response.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
            )
        )

        return response

    # ----------------------------------------------
    # 두 번째 LLM 호출 기록
    # ----------------------------------------------

    def summarize(self, message, results):

        self.summary_count += 1

        self.last_results = list(results)

        print("\n[서버 도구 실행 결과]")

        for result in results:

            print(
                json.dumps(
                    result.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
            )

        print("\n[LLM 2차 호출]")

        return super().summarize(
            message,
            results,
        )


# ==================================================
# 3. 공통 검증 함수
# ==================================================

def require(condition, message):

    if not condition:

        raise AssertionError(message)


def print_response(response):

    print("\n[최종 Agent 응답]")

    print(
        json.dumps(
            response.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
    )


def require_message(response):

    if isinstance(response, ErrorResponse):

        raise AssertionError(
            f"Agent 오류 발생: {response.code} "
            f"- {response.message}"
        )

    require(
        isinstance(response, MessageResponse),
        "일반 응답 객체가 반환되지 않았습니다.",
    )


# ==================================================
# 4. 테스트 1: 일반 대화
# ==================================================

def test_normal_conversation(agent, llm):

    print("\n" + "=" * 55)

    print("TEST 1. 일반 대화")

    print("=" * 55)

    llm.reset()

    response = agent.run(
        "안녕! 너는 어떤 AI인지 소개해 줘.",
        user_id=TEST_USER_ID,
    )

    print_response(response)

    require_message(response)

    require(
        isinstance(
            llm.last_selection,
            MessageResponse,
        ),
        "일반 대화에서 불필요한 도구 요청이 발생했습니다.",
    )

    require(
        llm.select_count == 1,
        "첫 번째 LLM 호출 횟수가 올바르지 않습니다.",
    )

    require(
        llm.summary_count == 0,
        "일반 대화에서 불필요한 두 번째 호출이 발생했습니다.",
    )

    print("\n[PASS] 일반 대화 테스트")


# ==================================================
# 5. 테스트 2: 주간 작업 조회
# ==================================================

def test_weekly_tasks(agent, llm):

    print("\n" + "=" * 55)

    print("TEST 2. 주간 작업 조회")

    print("=" * 55)

    llm.reset()

    response = agent.run(
        (
            "2026년 11월 30일에 시작하는 주의 "
            "작업 목록을 조회해 줘. "
            "각 작업의 예상 소요 시간과 "
            "전체 예상 소요 시간을 분 단위로 알려줘."
        ),
        user_id=TEST_USER_ID,
    )

    print_response(response)

    require_message(response)

    # ----------------------------------------------
    # LLM이 도구 실행을 요청했는지 확인
    # ----------------------------------------------

    require(
        isinstance(
            llm.last_selection,
            ToolCallResponse,
        ),
        "LLM이 작업 조회 도구를 요청하지 않았습니다.",
    )

    calls = llm.last_selection.tool_calls

    require(
        len(calls) == 1,
        "예상한 도구 호출 수와 다릅니다.",
    )

    require(
        calls[0].name == "get_weekly_tasks",
        "올바른 조회 도구가 선택되지 않았습니다.",
    )

    require(
        calls[0].arguments.get("week_start")
        == TEST_WEEK_START,
        "주간 작업 조회 날짜가 올바르지 않습니다.",
    )

    # ----------------------------------------------
    # 서버가 실행한 도구 결과 확인
    # ----------------------------------------------

    require(
        len(llm.last_results) == 1,
        "도구 실행 결과가 올바르게 전달되지 않았습니다.",
    )

    result = llm.last_results[0]

    require(
        result.status == "success",
        "도구 실행이 성공하지 않았습니다.",
    )

    require(
        result.call_id == calls[0].call_id,
        "도구 호출 ID가 일치하지 않습니다.",
    )

    require(
        result.data is not None,
        "도구 실행 데이터가 없습니다.",
    )

    require(
        result.data.get("total_minutes") == 180,
        "도구 결과의 예상 소요 시간이 올바르지 않습니다.",
    )

    # ----------------------------------------------
    # 실제 LLM 호출 횟수 확인
    # ----------------------------------------------

    require(
        llm.select_count == 1,
        "첫 번째 LLM 호출 횟수가 올바르지 않습니다.",
    )

    require(
        llm.summary_count == 1,
        "도구 결과가 모델에 재전달되지 않았습니다.",
    )

    # ----------------------------------------------
    # 최종 응답 데이터 반영 여부 확인
    # ----------------------------------------------

    require(
        response.content.startswith(
            "[테스트용 데이터]"
        ),
        "Mock 데이터 표시가 누락되었습니다.",
    )

    for title in ["논문 읽기", "프로젝트 개발"]:

        require(
            title in response.content,
            f"최종 응답에 작업명이 누락되었습니다: {title}",
        )

    
    # 작업별 예상 소요 시간 검증
    # 일반 문장과 Markdown 표 형식을 모두 허용한다.

    expected_tasks = {
        "논문 읽기": 60,
        "프로젝트 개발": 120,
    }

    response_lines = response.content.splitlines()

    # Markdown 표에 분 단위가 명시되어 있는지 확인
    has_minutes_header = any(
        "|" in line
        and re.search(
            r"시간\s*\(\s*분\s*\)",
            line,
        )
        for line in response_lines
    )

    for title, minutes in expected_tasks.items():

        matched = False

        for line in response_lines:

            if title not in line:
                continue

            # 일반 문장: 논문 읽기 60분
            text_pattern = (
                rf"(?<!\d){minutes}\s*분"
            )

            if re.search(text_pattern, line):

                matched = True

                break

            # Markdown 표: | 논문 읽기 | 60 |
            if has_minutes_header and "|" in line:

                cells = [
                    cell.strip().replace("**", "")
                    for cell in line.split("|")
                ]

                if str(minutes) in cells:

                    matched = True

                    break

        require(
            matched,
            f"작업별 예상 시간이 올바르지 않습니다: "
            f"{title} - {minutes}분",
        )

    # 전체 예상 소요 시간 검증
    total_pattern = r"(?<!\d)180\s*분"

    require(
        re.search(
            total_pattern,
            response.content,
        ),
        "전체 예상 소요 시간 180분이 누락되었습니다.",
    )


    print("\n[PASS] 주간 작업 조회 전체 흐름 테스트")


# ==================================================
# 6. 테스트 3: 승인 필요 도구 차단
# ==================================================

def test_approval_block():

    print("\n" + "=" * 55)

    print("TEST 3. 승인 필요 도구 차단")

    print("=" * 55)

    from dataclasses import replace

    from app.agents.tools import ToolRegistry

    original = create_mock_registry().get(
        "apply_plan_change"
    )

    require(
        original is not None,
        "승인 필요 도구가 등록되어 있지 않습니다.",
    )

    handler = Mock(
        return_value={"persisted": True}
    )

    registry = ToolRegistry()

    registry.register(
        replace(
            original,
            handler=handler,
        )
    )

    executor = ToolExecutor(registry)

    call = ToolCall(
        call_id="approval_test_001",
        name="apply_plan_change",
        arguments={
            "proposal_id": 15,
        },
    )

    result = executor.execute(
        call,
        user_id=TEST_USER_ID,
    )

    print(
        result.model_dump_json(indent=2)
    )

    require(
        result.status == "approval_required",
        "승인 필요 상태가 반환되지 않았습니다.",
    )

    require(
        result.data is not None
        and result.data.get("executed") is False,
        "미실행 상태가 확인되지 않았습니다.",
    )

    handler.assert_not_called()

    print("실제 Handler 호출 횟수:", handler.call_count)

    print("\n[PASS] 승인 필요 도구 차단 테스트")


# ==================================================
# 7. 테스트 4: 등록되지 않은 도구 차단
# ==================================================

def test_unknown_tool():

    print("\n" + "=" * 55)

    print("TEST 4. 등록되지 않은 도구 차단")

    print("=" * 55)

    executor = ToolExecutor(
        create_mock_registry()
    )

    call = ToolCall(
        call_id="unknown_test_001",
        name="unknown_tool",
        arguments={},
    )

    result = executor.execute(
        call,
        user_id=TEST_USER_ID,
    )

    print(
        result.model_dump_json(indent=2)
    )

    require(
        result.status == "error",
        "미등록 도구가 차단되지 않았습니다.",
    )

    require(
        result.error is not None
        and result.error.code == "UNKNOWN_TOOL",
        "올바른 오류 코드가 반환되지 않았습니다.",
    )

    print("\n[PASS] 미등록 도구 차단 테스트")


# ==================================================
# 8. 전체 테스트 실행
# ==================================================

def main():

    print("=" * 55)

    print("AIMO B2-02 Agent 통합 테스트")

    print("=" * 55)

    print(
        "주의: 실제 BAZE API와 "
        "Mock Backend Tool을 사용합니다."
    )

    llm = TracedBazeAgentLLM()

    registry = create_mock_registry()

    agent = AgentOrchestrator(
        llm=llm,
        registry=registry,
    )

    tests = [
        (
            "일반 대화",
            lambda: test_normal_conversation(
                agent,
                llm,
            ),
        ),
        (
            "주간 작업 조회",
            lambda: test_weekly_tasks(
                agent,
                llm,
            ),
        ),
        (
            "승인 필요 도구 차단",
            test_approval_block,
        ),
        (
            "미등록 도구 차단",
            test_unknown_tool,
        ),
    ]

    passed = []

    failed = []

    for name, test in tests:

        try:

            test()

            passed.append(name)

        except Exception as error:

            failed.append(name)

            print(
                f"\n[FAIL] {name}"
            )

            print(
                "오류 타입:",
                type(error).__name__,
            )

            # API 오류 본문이나 민감한 데이터는
            # 그대로 출력하지 않는다.
            if isinstance(error, AssertionError):

                print("검증 실패:", str(error))

    # ----------------------------------------------
    # 최종 결과
    # ----------------------------------------------

    print("\n" + "=" * 55)

    print("최종 테스트 결과")

    print("=" * 55)

    for name in passed:

        print(f"[PASS] {name}")

    for name in failed:

        print(f"[FAIL] {name}")

    print(
        f"\n전체: {len(tests)}개"
    )

    print(
        f"성공: {len(passed)}개"
    )

    print(
        f"실패: {len(failed)}개"
    )

    if failed:

        print("\n[결과] 추가 확인이 필요합니다.")

        raise SystemExit(1)

    print("\n[결과] Agent 통합 테스트 통과")


if __name__ == "__main__":

    main()
