
"""AIMO Tool 정의 및 Registry 테스트."""

import pytest
from pydantic import ValidationError

from app.agents.tools import (
    ToolRegistry,
    ToolType,
    create_mock_registry,
)

from app.agents.tools.definitions import (
    GetWeeklyTasksArguments,
    SetWeeklyAvailabilityArguments,
    ApplyPlanChangeArguments,
)

from app.schemas.task import TaskOut


# ==================================================
# 1. Registry 생성 및 도구 등록 테스트
# ==================================================

def test_empty_registry():

    registry = ToolRegistry()

    assert registry.list_tools() == []


def test_mock_registry():

    registry = create_mock_registry()

    assert len(registry.list_tools()) == 3

    assert registry.contains("get_weekly_tasks")
    assert registry.contains("set_weekly_availability")
    assert registry.contains("apply_plan_change")


def test_get_registered_tool():

    registry = create_mock_registry()

    tool = registry.get("get_weekly_tasks")

    assert tool is not None
    assert tool.name == "get_weekly_tasks"
    assert callable(tool.handler)


def test_unknown_tool():

    registry = create_mock_registry()

    assert registry.get("unknown_tool") is None

    assert not registry.contains("unknown_tool")


def test_duplicate_registration():

    registry = create_mock_registry()

    tool = registry.get("get_weekly_tasks")

    with pytest.raises(ValueError):
        registry.register(tool)


# ==================================================
# 2. 도구 유형 및 승인 정책 테스트
# ==================================================

def test_read_tool_type():

    registry = create_mock_registry()

    tool = registry.get("get_weekly_tasks")

    assert tool.tool_type == ToolType.READ
    assert tool.requires_approval is False


def test_write_tool_type():

    registry = create_mock_registry()

    tool = registry.get("set_weekly_availability")

    assert tool.tool_type == ToolType.WRITE
    assert tool.requires_approval is False


def test_approval_required_tool():

    registry = create_mock_registry()

    tool = registry.get("apply_plan_change")

    assert tool.tool_type == ToolType.APPROVAL_REQUIRED
    assert tool.requires_approval is True


# ==================================================
# 3. Function Calling 스키마 테스트
# ==================================================

def test_default_function_schemas():

    registry = create_mock_registry()

    schemas = registry.get_function_schemas()

    assert len(schemas) == 1

    assert schemas[0]["name"] == "get_weekly_tasks"


def test_all_function_schemas():

    registry = create_mock_registry()

    schemas = registry.get_function_schemas(
        include_write_tools=True,
    )

    assert len(schemas) == 3

    for schema in schemas:

        assert schema["type"] == "function"
        assert schema["strict"] is True

        parameters = schema["parameters"]

        assert parameters["type"] == "object"

        assert parameters[
            "additionalProperties"
        ] is False

        # 모델이 user_id나 승인 상태를 지정하지 못하도록 확인
        assert "user_id" not in parameters["properties"]
        assert "approved" not in parameters["properties"]


# ==================================================
# 4. 도구 인자 모델 테스트
# ==================================================

def test_valid_week_start():

    arguments = GetWeeklyTasksArguments(
        week_start="2026-11-30",
    )

    assert arguments.week_start == "2026-11-30"


def test_invalid_weekday():

    with pytest.raises(ValidationError):

        GetWeeklyTasksArguments(
            week_start="2026-12-01",
        )


def test_invalid_date():

    with pytest.raises(ValidationError):

        GetWeeklyTasksArguments(
            week_start="2026-02-30",
        )


def test_valid_availability():

    arguments = SetWeeklyAvailabilityArguments(
        week_start="2026-11-30",
        available_minutes=240,
    )

    assert arguments.available_minutes == 240


def test_negative_availability():

    with pytest.raises(ValidationError):

        SetWeeklyAvailabilityArguments(
            week_start="2026-11-30",
            available_minutes=-60,
        )


def test_excessive_availability():

    with pytest.raises(ValidationError):

        SetWeeklyAvailabilityArguments(
            week_start="2026-11-30",
            available_minutes=10081,
        )


def test_invalid_proposal_id():

    with pytest.raises(ValidationError):

        ApplyPlanChangeArguments(
            proposal_id=0,
        )


def test_forbidden_user_id():

    with pytest.raises(ValidationError):

        GetWeeklyTasksArguments(
            week_start="2026-11-30",
            user_id="another_user",
        )


def test_forbidden_approval_argument():

    with pytest.raises(ValidationError):

        ApplyPlanChangeArguments(
            proposal_id=1,
            approved=True,
        )


# ==================================================
# 5. Mock 조회 도구 확인
# ==================================================


def test_mock_read_handler():

    registry = create_mock_registry()

    tool = registry.get("get_weekly_tasks")

    result = tool.handler(
        user_id="test_user",
        week_start="2026-11-30",
    )

    assert result["mock"] is True
    assert len(result["tasks"]) == 2
    assert result["total_minutes"] == 180
    assert result["remaining_minutes"] == 180

    # 서비스 백엔드 스키마와 일치하는지 검증
    for task in result["tasks"]:

        validated = TaskOut.model_validate(task)

        assert task == validated.model_dump(mode="json")
        assert "est_minutes" in task
        assert "estimate_minutes" not in task

    assert result["tasks"][0]["est_minutes"] == 60
    assert result["tasks"][1]["est_minutes"] == 120
