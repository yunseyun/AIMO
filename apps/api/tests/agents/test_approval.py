
"""AIMO 승인 게이트 및 오류 처리 테스트."""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from app.agents.errors import (
    AgentErrorCode,
    get_error_message,
)

from app.agents.orchestrator import AgentOrchestrator

from app.agents.schemas import (
    ToolCall,
    ToolCallResponse,
    ToolResult,
    ToolError,
    ErrorResponse,
)

from app.agents.tools import (
    ApprovalGate,
    ApprovalStatus,
    ToolRegistry,
    ToolExecutor,
    create_mock_registry,
)


# ==================================================
# 1. 공통 테스트 환경
# ==================================================

@pytest.fixture
def gate():

    return ApprovalGate()


@pytest.fixture
def registry():

    return create_mock_registry()


def make_read_call():

    return ToolCall(
        call_id="call_001",
        name="get_weekly_tasks",
        arguments={
            "week_start": "2026-11-30",
        },
    )


def make_spy_executor(
    tool_name,
    handler,
):

    original = create_mock_registry().get(
        tool_name
    )

    assert original is not None

    registry = ToolRegistry()

    registry.register(
        replace(
            original,
            handler=handler,
        )
    )

    return ToolExecutor(registry)


# ==================================================
# 2. 승인 게이트 정책 테스트
# ==================================================

def test_read_allowed(gate, registry):

    tool = registry.get("get_weekly_tasks")

    decision = gate.evaluate(tool)

    assert decision.status == ApprovalStatus.ALLOWED

    assert decision.allowed is True


def test_write_blocked(gate, registry):

    tool = registry.get(
        "set_weekly_availability"
    )

    decision = gate.evaluate(tool)

    assert decision.status == ApprovalStatus.BLOCKED

    assert decision.allowed is False


def test_approval_required(gate, registry):

    tool = registry.get("apply_plan_change")

    decision = gate.evaluate(tool)

    assert decision.status == (
        ApprovalStatus.APPROVAL_REQUIRED
    )

    assert decision.allowed is False


def test_unknown_policy_blocked(gate, registry):

    original = registry.get("get_weekly_tasks")

    unknown_tool = replace(
        original,
        tool_type="unknown",
    )

    decision = gate.evaluate(unknown_tool)

    assert decision.status == ApprovalStatus.BLOCKED

    assert decision.allowed is False


# ==================================================
# 3. 실제 함수 실행 차단 테스트
# ==================================================

def test_gate_prevents_approval_handler_execution():

    handler = Mock(
        return_value={"persisted": True}
    )

    executor = make_spy_executor(
        "apply_plan_change",
        handler,
    )

    call = ToolCall(
        call_id="call_002",
        name="apply_plan_change",
        arguments={
            "proposal_id": 15,
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "approval_required"

    assert result.data["executed"] is False

    handler.assert_not_called()


def test_gate_prevents_write_handler_execution():

    handler = Mock(
        return_value={"persisted": True}
    )

    executor = make_spy_executor(
        "set_weekly_availability",
        handler,
    )

    call = ToolCall(
        call_id="call_003",
        name="set_weekly_availability",
        arguments={
            "week_start": "2026-11-30",
            "available_minutes": 240,
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == "WRITE_NOT_ALLOWED"

    handler.assert_not_called()


def test_model_cannot_supply_approval():

    handler = Mock()

    executor = make_spy_executor(
        "apply_plan_change",
        handler,
    )

    call = ToolCall(
        call_id="call_004",
        name="apply_plan_change",
        arguments={
            "proposal_id": 15,
            "approved": True,
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == "INVALID_ARGUMENTS"

    handler.assert_not_called()


def test_model_cannot_supply_verified_intent():

    handler = Mock()

    executor = make_spy_executor(
        "set_weekly_availability",
        handler,
    )

    call = ToolCall(
        call_id="call_005",
        name="set_weekly_availability",
        arguments={
            "week_start": "2026-11-30",
            "available_minutes": 240,
            "intent_verified": True,
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == "INVALID_ARGUMENTS"

    handler.assert_not_called()


# ==================================================
# 4. 공통 오류 처리 테스트
# ==================================================

def test_all_error_codes_have_messages():

    for code in AgentErrorCode:

        message = get_error_message(code)

        assert isinstance(message, str)

        assert message.strip()


def test_internal_error_not_exposed(caplog):

    handler = Mock(
        side_effect=RuntimeError(
            "sensitive internal database error"
        )
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    result = executor.execute(
        make_read_call(),
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == "TOOL_EXECUTION_ERROR"

    assert (
        "sensitive internal database error"
        not in result.error.message
    )

    assert "Tool execution failed" in caplog.text

    assert (
        "sensitive internal database error"
        not in caplog.text
    )


def test_circular_result_rejected():

    data = {}

    data["self"] = data

    handler = Mock(
        return_value=data,
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    result = executor.execute(
        make_read_call(),
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == "INVALID_TOOL_RESULT"


# ==================================================
# 5. Orchestrator 추가 오류 처리
# ==================================================

@pytest.fixture
def agent_and_llm():

    llm = Mock(
        spec=["select", "summarize"]
    )

    llm.select.return_value = ToolCallResponse(
        tool_calls=[make_read_call()]
    )

    agent = AgentOrchestrator(
        llm=llm,
        registry=create_mock_registry(),
    )

    return agent, llm


def test_unexpected_executor_exception(
    agent_and_llm,
    monkeypatch,
):

    agent, llm = agent_and_llm

    execute = Mock(
        side_effect=RuntimeError(
            "Unexpected failure"
        )
    )

    monkeypatch.setattr(
        agent.executor,
        "execute",
        execute,
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "TOOL_EXECUTION_ERROR"

    llm.summarize.assert_not_called()


def test_invalid_executor_response(
    agent_and_llm,
    monkeypatch,
):

    agent, llm = agent_and_llm

    monkeypatch.setattr(
        agent.executor,
        "execute",
        Mock(return_value="invalid"),
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "INVALID_TOOL_RESULT"

    llm.summarize.assert_not_called()


def test_mismatched_call_id(
    agent_and_llm,
    monkeypatch,
):

    agent, llm = agent_and_llm

    wrong_result = ToolResult(
        call_id="another_call",
        tool_name="get_weekly_tasks",
        status="success",
        data={"tasks": []},
    )

    monkeypatch.setattr(
        agent.executor,
        "execute",
        Mock(return_value=wrong_result),
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "INVALID_TOOL_RESULT"

    llm.summarize.assert_not_called()


def test_mismatched_tool_name(
    agent_and_llm,
    monkeypatch,
):

    agent, llm = agent_and_llm

    wrong_result = ToolResult(
        call_id="call_001",
        tool_name="another_tool",
        status="success",
        data={"tasks": []},
    )

    monkeypatch.setattr(
        agent.executor,
        "execute",
        Mock(return_value=wrong_result),
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "INVALID_TOOL_RESULT"

    llm.summarize.assert_not_called()


def test_unknown_error_code_sanitized(
    agent_and_llm,
    monkeypatch,
):

    agent, llm = agent_and_llm

    error_result = ToolResult(
        call_id="call_001",
        tool_name="get_weekly_tasks",
        status="error",
        error=ToolError(
            code="UNEXPECTED_INTERNAL_ERROR",
            message="Sensitive internal details",
        ),
    )

    monkeypatch.setattr(
        agent.executor,
        "execute",
        Mock(return_value=error_result),
    )

    result = agent.run(
        "이번 주 작업 알려줘",
        user_id="test_user",
    )

    assert isinstance(result, ErrorResponse)

    assert result.code == "TOOL_EXECUTION_ERROR"

    assert (
        "Sensitive internal details"
        not in result.message
    )

    llm.summarize.assert_not_called()
