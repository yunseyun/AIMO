
"""AIMO Agent Orchestrator 전체 흐름 테스트."""

from unittest.mock import Mock

import pytest

from app.agents.orchestrator import (
    AgentOrchestrator,
    MAX_TOOL_CALLS,
)

from app.agents.schemas import (
    MessageResponse,
    ToolCall,
    ToolCallResponse,
    ErrorResponse,
)

from app.agents.tools import create_mock_registry


# ==================================================
# 1. 공통 테스트 환경
# ==================================================

@pytest.fixture
def llm():

    return Mock(
        spec=["select", "summarize"]
    )


@pytest.fixture
def agent(llm):

    return AgentOrchestrator(
        llm=llm,
        registry=create_mock_registry(),
    )


def make_tool_call(
    name="get_weekly_tasks",
    arguments=None,
    call_id="call_001",
):

    if arguments is None:

        arguments = {
            "week_start": "2026-11-30"
        }

    return ToolCall(
        call_id=call_id,
        name=name,
        arguments=arguments,
    )


# ==================================================
# 2. 일반 대화
# ==================================================

def test_normal_conversation(
    agent,
    llm,
):

    llm.select.return_value = (
        MessageResponse(
            content="안녕! 나는 아이모야."
        )
    )

    result = agent.run(
        "안녕",
        user_id="test_user",
    )

    assert isinstance(
        result,
        MessageResponse,
    )

    assert result.content == (
        "안녕! 나는 아이모야."
    )

    llm.select.assert_called_once()

    llm.summarize.assert_not_called()


# ==================================================
# 3. 조회 도구 전체 실행 흐름
# ==================================================

def test_tool_execution_flow(
    agent,
    llm,
):

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call()
            ]
        )
    )

    llm.summarize.return_value = (
        MessageResponse(
            content=(
                "논문 읽기 60분, "
                "프로젝트 개발 120분"
            )
        )
    )

    result = agent.run(
        "이번 주 할 일 알려줘",
        user_id="test_user",
    )

    assert isinstance(
        result,
        MessageResponse,
    )

    assert result.content.startswith(
        "[테스트용 데이터]"
    )

    assert "논문 읽기 60분" in result.content

    llm.select.assert_called_once()

    llm.summarize.assert_called_once()

    message, results = (
        llm.summarize.call_args.args
    )

    assert message == "이번 주 할 일 알려줘"

    assert len(results) == 1

    assert results[0].status == "success"

    assert results[0].data[
        "total_minutes"
    ] == 180


def test_multiple_tool_calls(
    agent,
    llm,
):

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call(
                    call_id="call_001",
                ),
                make_tool_call(
                    call_id="call_002",
                    arguments={
                        "week_start": "2026-12-07"
                    },
                ),
            ]
        )
    )

    llm.summarize.return_value = (
        MessageResponse(
            content="두 주의 작업을 조회했어."
        )
    )

    result = agent.run(
        "이번 주와 다음 주 할 일 알려줘",
        user_id="test_user",
    )

    assert isinstance(
        result,
        MessageResponse,
    )

    _, results = (
        llm.summarize.call_args.args
    )

    assert len(results) == 2

    assert all(
        result.status == "success"
        for result in results
    )


def test_only_read_tools_exposed(
    agent,
    llm,
):

    llm.select.return_value = (
        MessageResponse(content="안녕!")
    )

    agent.run(
        "안녕",
        user_id="test_user",
    )

    _, tools = llm.select.call_args.args

    names = [
        tool["name"]
        for tool in tools
    ]

    assert names == ["get_weekly_tasks"]


# ==================================================
# 4. 잘못된 사용자 입력
# ==================================================

def test_empty_message(
    agent,
    llm,
):

    result = agent.run(
        "   ",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "INVALID_MESSAGE"

    llm.select.assert_not_called()


def test_invalid_user_context(
    agent,
    llm,
):

    result = agent.run(
        "이번 주 할 일 알려줘",
        user_id="",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == (
        "INVALID_USER_CONTEXT"
    )

    llm.select.assert_not_called()


# ==================================================
# 5. 잘못된 도구 호출
# ==================================================

def test_invalid_tool_arguments(
    agent,
    llm,
):

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call(
                    arguments={
                        "week_start": "invalid"
                    },
                )
            ]
        )
    )

    result = agent.run(
        "이번 주 할 일 알려줘",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "INVALID_ARGUMENTS"

    llm.summarize.assert_not_called()


def test_unknown_tool_blocked(
    agent,
    llm,
    monkeypatch,
):

    execute = Mock()

    monkeypatch.setattr(
        agent.executor,
        "execute",
        execute,
    )

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call(
                    name="unknown_tool",
                    arguments={},
                )
            ]
        )
    )

    result = agent.run(
        "작업 조회",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "TOOL_NOT_AVAILABLE"

    execute.assert_not_called()

    llm.summarize.assert_not_called()


def test_approval_tool_blocked(
    agent,
    llm,
    monkeypatch,
):

    execute = Mock()

    monkeypatch.setattr(
        agent.executor,
        "execute",
        execute,
    )

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call(
                    name="apply_plan_change",
                    arguments={
                        "proposal_id": 15
                    },
                )
            ]
        )
    )

    result = agent.run(
        "계획 변경해줘",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "TOOL_NOT_AVAILABLE"

    execute.assert_not_called()

    llm.summarize.assert_not_called()


def test_tool_call_limit(
    agent,
    llm,
    monkeypatch,
):

    execute = Mock()

    monkeypatch.setattr(
        agent.executor,
        "execute",
        execute,
    )

    calls = [
        make_tool_call(
            call_id=f"call_{i}",
        )
        for i in range(MAX_TOOL_CALLS + 1)
    ]

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=calls,
        )
    )

    result = agent.run(
        "작업 조회",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == (
        "TOOL_CALL_LIMIT_EXCEEDED"
    )

    execute.assert_not_called()


# ==================================================
# 6. LLM 호출 오류 처리
# ==================================================

def test_first_llm_failure(
    agent,
    llm,
):

    llm.select.side_effect = (
        RuntimeError("Internal API error")
    )

    result = agent.run(
        "안녕",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "LLM_REQUEST_ERROR"

    assert (
        "Internal API error"
        not in result.message
    )


def test_summary_failure(
    agent,
    llm,
):

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call()
            ]
        )
    )

    llm.summarize.side_effect = (
        RuntimeError("Summary failure")
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "LLM_SUMMARY_ERROR"


def test_invalid_llm_response(
    agent,
    llm,
):

    llm.select.return_value = {
        "type": "unknown"
    }

    result = agent.run(
        "안녕",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == "INVALID_LLM_RESPONSE"


def test_invalid_final_response(
    agent,
    llm,
):

    llm.select.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call()
            ]
        )
    )

    llm.summarize.return_value = (
        ToolCallResponse(
            tool_calls=[
                make_tool_call()
            ]
        )
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(
        result,
        ErrorResponse,
    )

    assert result.code == (
        "INVALID_FINAL_RESPONSE"
    )
