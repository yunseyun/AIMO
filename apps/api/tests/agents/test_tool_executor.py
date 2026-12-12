
"""AIMO Tool Executor 단위 테스트."""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from app.agents.schemas import ToolCall

from app.agents.tools import (
    ToolExecutor,
    ToolRegistry,
    create_mock_registry,
)


# ==================================================
# 1. 공통 테스트 환경
# ==================================================

@pytest.fixture
def executor():

    return ToolExecutor(
        create_mock_registry()
    )


def make_call(
    name: str,
    arguments: dict,
) -> ToolCall:

    return ToolCall(
        call_id="call_001",
        name=name,
        arguments=arguments,
    )


def make_spy_executor(
    tool_name: str,
    handler: Mock,
) -> ToolExecutor:
    """함수 호출 여부를 검증하는 테스트용 Executor."""

    original_registry = create_mock_registry()
    original_tool = original_registry.get(tool_name)

    assert original_tool is not None

    registry = ToolRegistry()

    registry.register(
        replace(
            original_tool,
            handler=handler,
        )
    )

    return ToolExecutor(registry)


# ==================================================
# 2. 정상적인 조회 도구 실행
# ==================================================

def test_execute_read_tool(executor):

    call = make_call(
        "get_weekly_tasks",
        {
            "week_start": "2026-11-30",
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "success"
    assert result.data["mock"] is True
    assert result.data["total_minutes"] == 180
    assert len(result.data["tasks"]) == 2
    assert result.error is None


def test_result_preserves_call_id(executor):

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.call_id == call.call_id
    assert result.tool_name == call.name


def test_server_user_id_passed_to_handler():

    handler = Mock(
        return_value={"tasks": []}
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="authenticated_user",
    )

    assert result.status == "success"

    handler.assert_called_once_with(
        user_id="authenticated_user",
        week_start="2026-11-30",
    )


# ==================================================
# 3. 잘못된 도구 및 인자 검증
# ==================================================

def test_unknown_tool(executor):

    call = make_call(
        "unknown_tool",
        {},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"
    assert result.error.code == "UNKNOWN_TOOL"


def test_missing_arguments(executor):

    call = make_call(
        "get_weekly_tasks",
        {},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"
    assert result.error.code == "INVALID_ARGUMENTS"


def test_invalid_week_start(executor):

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-12-01"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"
    assert result.error.code == "INVALID_ARGUMENTS"


def test_invalid_argument_type(executor):

    call = make_call(
        "get_weekly_tasks",
        {"week_start": 20261130},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"
    assert result.error.code == "INVALID_ARGUMENTS"


def test_model_cannot_override_user_id():

    handler = Mock(
        return_value={"tasks": []}
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {
            "week_start": "2026-11-30",
            "user_id": "another_user",
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"
    assert result.error.code == "INVALID_ARGUMENTS"

    handler.assert_not_called()


def test_invalid_user_context():

    handler = Mock(
        return_value={"tasks": []}
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="   ",
    )

    assert result.status == "error"

    assert result.error.code == (
        "INVALID_USER_CONTEXT"
    )

    handler.assert_not_called()


def test_invalid_arguments_prevent_execution():

    handler = Mock(
        return_value={"tasks": []}
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "invalid"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    handler.assert_not_called()


# ==================================================
# 4. 상태 변경 및 승인 차단 테스트
# ==================================================

def test_write_tool_blocked():

    handler = Mock(
        return_value={"persisted": False}
    )

    executor = make_spy_executor(
        "set_weekly_availability",
        handler,
    )

    call = make_call(
        "set_weekly_availability",
        {
            "week_start": "2026-11-30",
            "available_minutes": 240,
        },
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == (
        "WRITE_NOT_ALLOWED"
    )

    handler.assert_not_called()


def test_approval_required_tool_blocked():

    handler = Mock(
        return_value={"persisted": False}
    )

    executor = make_spy_executor(
        "apply_plan_change",
        handler,
    )

    call = make_call(
        "apply_plan_change",
        {"proposal_id": 15},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "approval_required"
    assert result.error is None

    handler.assert_not_called()


def test_fake_approval_argument_rejected():

    handler = Mock(
        return_value={"persisted": False}
    )

    executor = make_spy_executor(
        "apply_plan_change",
        handler,
    )

    call = make_call(
        "apply_plan_change",
        {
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


# ==================================================
# 5. 도구 실행 오류 처리
# ==================================================

def test_handler_exception():

    handler = Mock(
        side_effect=RuntimeError(
            "Internal database failure"
        )
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == (
        "TOOL_EXECUTION_ERROR"
    )

    assert (
        "Internal database failure"
        not in result.error.message
    )


def test_invalid_handler_result():

    handler = Mock(
        return_value="invalid result"
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == (
        "INVALID_TOOL_RESULT"
    )


def test_non_serializable_handler_result():

    handler = Mock(
        return_value={
            "value": object(),
        }
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == (
        "INVALID_TOOL_RESULT"
    )


def test_non_finite_number_rejected():

    handler = Mock(
        return_value={
            "value": float("nan"),
        }
    )

    executor = make_spy_executor(
        "get_weekly_tasks",
        handler,
    )

    call = make_call(
        "get_weekly_tasks",
        {"week_start": "2026-11-30"},
    )

    result = executor.execute(
        call,
        user_id="test_user",
    )

    assert result.status == "error"

    assert result.error.code == (
        "INVALID_TOOL_RESULT"
    )
