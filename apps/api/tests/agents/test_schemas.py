
"""Agent 내부 응답 스키마 검증 테스트."""

import pytest
from pydantic import ValidationError

from app.agents.schemas import (
    AGENT_RESPONSE_ADAPTER,
    MessageResponse,
    ToolCall,
    ToolCallResponse,
    ToolError,
    ToolResult,
    ErrorResponse,
)


# ==================================================
# 1. 일반 응답 테스트
# ==================================================

def test_message_response():
    response = MessageResponse(
        content="안녕하세요. 아이모입니다."
    )

    assert response.type == "message"
    assert response.content == (
        "안녕하세요. 아이모입니다."
    )


def test_empty_message():
    with pytest.raises(ValidationError):
        MessageResponse(content="   ")


def test_invalid_message_type():
    with pytest.raises(ValidationError):
        MessageResponse(content=123)


def test_extra_field():
    with pytest.raises(ValidationError):
        MessageResponse(
            content="안녕하세요.",
            approved=True,
        )


# ==================================================
# 2. 도구 호출 테스트
# ==================================================

def test_tool_call():
    call = ToolCall(
        call_id="call_001",
        name="get_weekly_tasks",
        arguments={
            "week_start": "2026-11-30"
        },
    )

    assert call.name == "get_weekly_tasks"

    assert call.arguments["week_start"] == (
        "2026-11-30"
    )


def test_invalid_tool_arguments():
    with pytest.raises(ValidationError):
        ToolCall(
            call_id="call_001",
            name="get_weekly_tasks",
            arguments="invalid",
        )


def test_empty_tool_calls():
    with pytest.raises(ValidationError):
        ToolCallResponse(tool_calls=[])


def test_duplicate_call_ids():

    call = ToolCall(
        call_id="call_001",
        name="get_weekly_tasks",
        arguments={},
    )

    with pytest.raises(ValidationError):
        ToolCallResponse(
            tool_calls=[call, call],
        )


# ==================================================
# 3. 도구 실행 결과 테스트
# ==================================================

def test_tool_success():
    result = ToolResult(
        call_id="call_001",
        tool_name="get_weekly_tasks",
        status="success",
        data={
            "total_minutes": 180
        },
    )

    assert result.status == "success"
    assert result.data["total_minutes"] == 180
    assert result.error is None


def test_success_without_data():
    with pytest.raises(ValidationError):
        ToolResult(
            call_id="call_001",
            tool_name="get_weekly_tasks",
            status="success",
        )


def test_success_with_error():
    with pytest.raises(ValidationError):
        ToolResult(
            call_id="call_001",
            tool_name="get_weekly_tasks",
            status="success",
            data={},
            error=ToolError(
                code="TEST_ERROR",
                message="테스트 오류",
            ),
        )


def test_approval_required():
    result = ToolResult(
        call_id="call_002",
        tool_name="apply_plan_change",
        status="approval_required",
        data={
            "proposal_id": 15
        },
    )

    assert result.status == "approval_required"
    assert result.error is None


def test_tool_error():
    result = ToolResult(
        call_id="call_003",
        tool_name="unknown_tool",
        status="error",
        error=ToolError(
            code="UNKNOWN_TOOL",
            message="등록되지 않은 도구입니다.",
        ),
    )

    assert result.status == "error"
    assert result.error.code == "UNKNOWN_TOOL"


def test_error_without_details():
    with pytest.raises(ValidationError):
        ToolResult(
            call_id="call_003",
            tool_name="unknown_tool",
            status="error",
        )


def test_error_with_success_data():
    with pytest.raises(ValidationError):
        ToolResult(
            call_id="call_003",
            tool_name="unknown_tool",
            status="error",
            data={"total_minutes": 180},
            error=ToolError(
                code="UNKNOWN_TOOL",
                message="등록되지 않은 도구입니다.",
            ),
        )


def test_invalid_result_status():
    with pytest.raises(ValidationError):
        ToolResult(
            call_id="call_001",
            tool_name="get_weekly_tasks",
            status="unknown",
        )


# ==================================================
# 4. 통합 응답 타입 테스트
# ==================================================

def test_parse_message_response():

    response = AGENT_RESPONSE_ADAPTER.validate_python(
        {
            "type": "message",
            "content": "안녕하세요.",
        }
    )

    assert isinstance(
        response,
        MessageResponse,
    )


def test_parse_tool_call_response():

    response = AGENT_RESPONSE_ADAPTER.validate_python(
        {
            "type": "tool_call",
            "tool_calls": [
                {
                    "call_id": "call_001",
                    "name": "get_weekly_tasks",
                    "arguments": {
                        "week_start": "2026-11-30"
                    },
                }
            ],
        }
    )

    assert isinstance(
        response,
        ToolCallResponse,
    )

    assert len(response.tool_calls) == 1


def test_parse_error_response():

    response = AGENT_RESPONSE_ADAPTER.validate_python(
        {
            "type": "error",
            "code": "LLM_ERROR",
            "message": "AI 응답 생성에 실패했습니다.",
        }
    )

    assert isinstance(
        response,
        ErrorResponse,
    )


def test_unknown_response_type():

    with pytest.raises(ValidationError):

        AGENT_RESPONSE_ADAPTER.validate_python(
            {
                "type": "unknown",
                "content": "잘못된 응답",
            }
        )


def test_message_response_ui_blocks_default_is_independent():
    from app.schemas.conversation import UiBlock

    first = MessageResponse(content="첫 응답")
    second = MessageResponse(content="두 번째 응답")
    first.ui_blocks.append(UiBlock(type="task_card", ref={"task_id": 1}))
    assert second.ui_blocks == []


@pytest.mark.parametrize("card_type", ["semester_card", "goal_card", "task_card", "replan_card"])
def test_message_response_accepts_ui_blocks(card_type):
    from app.schemas.conversation import UiBlock

    block = UiBlock(type=card_type, ref={})
    response = MessageResponse(content="확인해 주세요", ui_blocks=[block])
    assert response.model_dump(mode="json")["ui_blocks"] == [{"type": card_type, "ref": {}}]


def test_message_response_rejects_unknown_ui_block():
    with pytest.raises(ValidationError):
        MessageResponse.model_validate({
            "content": "확인해 주세요",
            "ui_blocks": [{"type": "unknown_card", "ref": {}}],
        })
