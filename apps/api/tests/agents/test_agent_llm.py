
"""Agent 전용 LLM 호출 및 응답 변환 테스트."""

import json

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.agents import agent_llm

from app.agents.agent_llm import (
    BazeAgentLLM,
    parse_llm_response,
)

from app.agents.prompts import SYSTEM_PROMPT

from app.agents.schemas import (
    MessageResponse,
    ToolCallResponse,
    ToolResult,
)
from datetime import date


# ==================================================
# 1. 테스트용 API 응답 생성
# ==================================================

def make_response(
    output=None,
    text="",
):

    return SimpleNamespace(
        status="completed",
        output=output or [],
        output_text=text,
    )


def make_function_call(
    arguments=None,
):

    if arguments is None:

        arguments = json.dumps({
            "week_start": "2026-11-30"
        })

    return SimpleNamespace(
        type="function_call",
        call_id="call_001",
        name="get_weekly_tasks",
        arguments=arguments,
    )


@pytest.fixture
def fake_client(monkeypatch):

    client = Mock()

    monkeypatch.setattr(
        agent_llm,
        "get_client",
        lambda: client,
    )

    monkeypatch.setenv(
        "OPENAI_MODEL",
        "test-model",
    )

    return client


# ==================================================
# 2. LLM 응답 변환 테스트
# ==================================================

def test_parse_message():

    response = make_response(
        text="안녕! 나는 아이모야.",
    )

    result = parse_llm_response(response)

    assert isinstance(
        result,
        MessageResponse,
    )

    assert result.content == (
        "안녕! 나는 아이모야."
    )


def test_parse_function_call():

    response = make_response(
        output=[make_function_call()],
    )

    result = parse_llm_response(response)

    assert isinstance(
        result,
        ToolCallResponse,
    )

    call = result.tool_calls[0]

    assert call.name == "get_weekly_tasks"

    assert call.call_id == "call_001"

    assert call.arguments == {
        "week_start": "2026-11-30"
    }


def test_parse_invalid_json():

    response = make_response(
        output=[
            make_function_call(
                arguments="{invalid"
            )
        ],
    )

    with pytest.raises(json.JSONDecodeError):

        parse_llm_response(response)


def test_parse_invalid_arguments_type():

    response = make_response(
        output=[
            make_function_call(
                arguments='"invalid"'
            )
        ],
    )

    with pytest.raises(ValidationError):

        parse_llm_response(response)


def test_parse_empty_response():

    response = make_response()

    with pytest.raises(ValidationError):

        parse_llm_response(response)


def test_parse_incomplete_response():

    response = make_response(
        text="미완성 응답",
    )

    response.status = "incomplete"

    with pytest.raises(ValueError):

        parse_llm_response(response)


# ==================================================
# 3. 첫 번째 LLM 호출 테스트
# ==================================================

def test_select_passes_system_prompt(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(text="안녕!")
    )

    llm = BazeAgentLLM()

    result = llm.select(
        "안녕",
        [],
    )

    assert isinstance(
        result,
        MessageResponse,
    )

    kwargs = (
        fake_client.responses.create
        .call_args.kwargs
    )

    assert kwargs["model"] == "test-model"

    assert kwargs["input"][0] == {
        "role": "developer",
        "content": SYSTEM_PROMPT,
    }

    assert kwargs["input"][1] == {
        "role": "user",
        "content": "안녕",
    }

    fake_client.close.assert_called_once()


def test_select_passes_tools(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(
            output=[make_function_call()]
        )
    )

    tools = [
        {
            "type": "function",
            "name": "get_weekly_tasks",
        }
    ]

    llm = BazeAgentLLM()

    result = llm.select(
        "이번 주 할 일 알려줘",
        tools,
    )

    assert isinstance(
        result,
        ToolCallResponse,
    )

    kwargs = (
        fake_client.responses.create
        .call_args.kwargs
    )

    assert kwargs["tools"] == tools

    assert kwargs["tool_choice"] == "auto"


# ==================================================
# 4. 도구 결과 재전달 테스트
# ==================================================

def test_summarize_passes_tool_results(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(
            text="총 예상 시간은 180분이야."
        )
    )

    llm = BazeAgentLLM()

    results = [
        ToolResult(
            call_id="call_001",
            tool_name="get_weekly_tasks",
            status="success",
            data={"total_minutes": 180},
        )
    ]

    response = llm.summarize(
        "이번 주 예상 시간 알려줘",
        results,
    )

    assert response.content == (
        "총 예상 시간은 180분이야."
    )

    kwargs = (
        fake_client.responses.create
        .call_args.kwargs
    )

    payload = json.loads(
        kwargs["input"][1]["content"]
    )

    assert payload["user_message"] == (
        "이번 주 예상 시간 알려줘"
    )

    assert payload["tool_results"][0][
        "data"
    ]["total_minutes"] == 180

    assert "tools" not in kwargs

    assert "previous_response_id" not in kwargs


def test_summary_rejects_additional_tool_call(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(
            output=[make_function_call()]
        )
    )

    llm = BazeAgentLLM()

    with pytest.raises(ValueError):

        llm.summarize(
            "이번 주 작업 알려줘",
            [],
        )


def test_client_closed_on_error(
    fake_client,
):

    fake_client.responses.create.side_effect = (
        RuntimeError("API failure")
    )

    llm = BazeAgentLLM()

    with pytest.raises(RuntimeError):

        llm.select("안녕", [])

    fake_client.close.assert_called_once()


# ==================================================
# 이전 대화 맥락 전달 테스트
# ==================================================

def test_select_passes_conversation_history(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(text="알겠어!")
    )

    history = [
        {
            "role": "user",
            "content": "이번 주에는 팀플이 많아.",
        },
        {
            "role": "assistant",
            "content": "많이 바쁘겠네.",
        },
    ]

    llm = BazeAgentLLM(
        history=history,
    )

    llm.select(
        "그거 고려해서 추천해 줘.",
        [],
    )

    kwargs = (
        fake_client.responses.create
        .call_args.kwargs
    )

    messages = kwargs["input"]

    assert messages[0]["role"] == "developer"

    assert messages[1:3] == history

    assert messages[-1] == {
        "role": "user",
        "content": "그거 고려해서 추천해 줘.",
    }

    assert "이전 대화 활용 규칙" in (
        messages[0]["content"]
    )


def test_summary_passes_conversation_history(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(text="작업을 확인했어.")
    )

    history = [
        {
            "role": "user",
            "content": "긴 작업은 부담스러워.",
        },
        {
            "role": "assistant",
            "content": "짧은 작업부터 추천할게.",
        },
    ]

    llm = BazeAgentLLM(
        history=history,
    )

    results = [
        ToolResult(
            call_id="call_001",
            tool_name="get_weekly_tasks",
            status="success",
            data={
                "total_minutes": 120,
            },
        )
    ]

    llm.summarize(
        "이번 주 작업 알려줘.",
        results,
    )

    kwargs = (
        fake_client.responses.create
        .call_args.kwargs
    )

    messages = kwargs["input"]

    assert messages[0]["role"] == "developer"

    assert messages[1:3] == history

    payload = json.loads(
        messages[-1]["content"]
    )

    assert payload["user_message"] == (
        "이번 주 작업 알려줘."
    )

    assert payload["tool_results"][0][
        "data"
    ]["total_minutes"] == 120


def test_chat_runtime_prompt_rules(
    fake_client,
):

    fake_client.responses.create.return_value = (
        make_response(text="알겠어.")
    )

    llm = BazeAgentLLM(
        reference_date=date(2026, 12, 13),
    )

    llm.select(
        "핵심 기능 코딩을 다음 주로 옮겨줘.",
        [],
    )

    kwargs = (
        fake_client.responses.create
        .call_args.kwargs
    )

    prompt = kwargs["input"][0]["content"]

    assert "2026-12-07" in prompt
    assert "현재 연동된 기능의 범위" in prompt
    assert "get_weekly_tasks뿐이다" in prompt
    assert "구조화된 function_call" in prompt
    assert "이 일반 대화 경로에서는 직접 실행할 수 없다" in prompt
    assert "조회하겠다는 약속만 남기고" in prompt
