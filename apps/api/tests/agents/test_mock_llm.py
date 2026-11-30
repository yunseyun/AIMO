
import pytest

from app.agents.llm_client import LLMError
from app.agents.mock_llm import call_mock_llm


def test_mock_llm_returns_response():
    """T01. 정상 메시지 입력 시 Mock 응답을 반환한다."""

    response = call_mock_llm("안녕")

    assert isinstance(response, str)
    assert response.startswith("[Mock AI]")
    assert "AIMO" in response


def test_mock_llm_empty_message():
    """T02. 빈 메시지 입력 시 오류를 발생시킨다."""

    with pytest.raises(
        LLMError,
        match="사용자 메시지가 비어 있습니다."
    ):
        call_mock_llm("")


def test_mock_llm_whitespace_message():
    """T03. 공백 메시지 입력 시 오류를 발생시킨다."""

    with pytest.raises(
        LLMError,
        match="사용자 메시지가 비어 있습니다."
    ):
        call_mock_llm("   ")
