
from unittest.mock import MagicMock

import httpx
import pytest

from openai import (
    AuthenticationError,
    APITimeoutError,
    APIConnectionError,
    RateLimitError,
    BadRequestError,
    APIError,
)

from app.agents import llm_client
from app.agents.llm_client import LLMError


@pytest.fixture
def fake_client(monkeypatch):
    """실제 API 호출을 대신할 가짜 클라이언트."""

    client = MagicMock()

    monkeypatch.setattr(
        llm_client,
        "get_client",
        lambda: client
    )

    return client


def make_request():
    """API 오류 재현에 사용할 가짜 요청."""

    return httpx.Request(
        "POST",
        "https://example.invalid/responses"
    )


def make_response(status_code):
    """API 오류 재현에 사용할 가짜 응답."""

    return httpx.Response(
        status_code,
        request=make_request()
    )


def test_llm_success(fake_client):
    """T09. 정상 AI 응답을 반환한다."""

    fake_client.responses.create.return_value.output_text = (
        "테스트용 AI 응답"
    )

    result = llm_client.call_llm("안녕")

    assert result == "테스트용 AI 응답"

    fake_client.responses.create.assert_called_once_with(
        model="test-model",
        input="안녕",
    )

    fake_client.close.assert_called_once()


def test_llm_empty_response(fake_client):
    """T10. 빈 응답은 오류로 처리한다."""

    fake_client.responses.create.return_value.output_text = ""

    with pytest.raises(
        LLMError,
        match="AI 응답에 텍스트가 없습니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_authentication_error(fake_client):
    """T11. API 인증 실패를 처리한다."""

    fake_client.responses.create.side_effect = (
        AuthenticationError(
            "Authentication failed",
            response=make_response(401),
            body=None,
        )
    )

    with pytest.raises(
        LLMError,
        match="API 인증에 실패했습니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_timeout_error(fake_client):
    """T12. API 시간 초과를 처리한다."""

    fake_client.responses.create.side_effect = (
        APITimeoutError(request=make_request())
    )

    with pytest.raises(
        LLMError,
        match="AI 응답 시간이 초과되었습니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_connection_error(fake_client):
    """T13. API 연결 실패를 처리한다."""

    fake_client.responses.create.side_effect = (
        APIConnectionError(request=make_request())
    )

    with pytest.raises(
        LLMError,
        match="AI 서버에 연결할 수 없습니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_rate_limit_error(fake_client):
    """T14. API 요청 한도 초과를 처리한다."""

    fake_client.responses.create.side_effect = (
        RateLimitError(
            "Rate limit exceeded",
            response=make_response(429),
            body=None,
        )
    )

    with pytest.raises(
        LLMError,
        match="API 요청 한도를 초과했습니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_bad_request_error(fake_client):
    """T15. 잘못된 API 요청을 처리한다."""

    fake_client.responses.create.side_effect = (
        BadRequestError(
            "Bad request",
            response=make_response(400),
            body=None,
        )
    )

    with pytest.raises(
        LLMError,
        match="잘못된 API 요청입니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_api_error(fake_client):
    """T16. 기타 API 오류를 처리한다."""

    fake_client.responses.create.side_effect = (
        APIError(
            "Unexpected API error",
            request=make_request(),
            body=None,
        )
    )

    with pytest.raises(
        LLMError,
        match="AI API 호출 중 문제가 발생했습니다."
    ):
        llm_client.call_llm("안녕")

    fake_client.close.assert_called_once()


def test_llm_empty_message():
    """T17. 빈 사용자 메시지를 차단한다."""

    with pytest.raises(
        LLMError,
        match="사용자 메시지가 비어 있습니다."
    ):
        llm_client.call_llm("")


def test_llm_whitespace_message():
    """T18. 공백만 있는 사용자 메시지를 차단한다."""

    with pytest.raises(
        LLMError,
        match="사용자 메시지가 비어 있습니다."
    ):
        llm_client.call_llm("   ")


def test_llm_missing_model(monkeypatch):
    """T19. 모델 설정 누락 시 클라이언트를 생성하지 않는다."""

    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    with pytest.raises(
        LLMError,
        match="AI 모델 설정이 누락되었습니다."
    ):
        llm_client.call_llm("안녕")


def test_llm_missing_api_key(monkeypatch):
    """T20. API Key 설정 누락을 처리한다."""

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(
        LLMError,
        match="AI API 설정이 누락되었습니다."
    ):
        llm_client.call_llm("안녕")


def test_llm_missing_base_url(monkeypatch):
    """T21. Base URL 설정 누락을 처리한다."""

    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    with pytest.raises(
        LLMError,
        match="AI API 설정이 누락되었습니다."
    ):
        llm_client.call_llm("안녕")
