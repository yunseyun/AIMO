
import pytest

from app.agents.llm_client import LLMError
from app.agents import llm_provider


def test_provider_mock_mode(monkeypatch):
    """T04. mock 모드에서 Mock 응답을 반환한다."""

    monkeypatch.setenv("AI_MODE", "mock")

    response = llm_provider.generate_response("안녕")

    assert response.startswith("[Mock AI]")


def test_provider_default_mode(monkeypatch):
    """T05. AI_MODE가 없으면 Mock 모드를 사용한다."""

    monkeypatch.delenv("AI_MODE", raising=False)

    response = llm_provider.generate_response("안녕")

    assert response.startswith("[Mock AI]")


def test_provider_empty_mode(monkeypatch):
    """T06. AI_MODE가 빈 값이면 Mock 모드를 사용한다."""

    monkeypatch.setenv("AI_MODE", "")

    response = llm_provider.generate_response("안녕")

    assert response.startswith("[Mock AI]")


def test_provider_invalid_mode(monkeypatch):
    """T07. 잘못된 실행 모드는 오류로 처리한다."""

    monkeypatch.setenv("AI_MODE", "invalid")

    with pytest.raises(
        LLMError,
        match="AI_MODE는 mock 또는 real이어야 합니다."
    ):
        llm_provider.generate_response("안녕")


def test_provider_real_mode(monkeypatch):
    """T08. real 모드에서 실제 AI 호출 경로를 선택한다."""

    monkeypatch.setenv("AI_MODE", "real")

    calls = []

    def fake_call_llm(message):
        calls.append(message)
        return "테스트용 실제 AI 응답"

    monkeypatch.setattr(
        llm_provider,
        "call_llm",
        fake_call_llm
    )

    response = llm_provider.generate_response("안녕")

    assert response == "테스트용 실제 AI 응답"
    assert calls == ["안녕"]
