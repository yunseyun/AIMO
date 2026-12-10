
import pytest

from app.agents import llm_client, llm_provider


@pytest.fixture(autouse=True)
def prevent_real_api_calls(monkeypatch):
    """모든 테스트에서 실제 AI API 호출을 방지한다."""

    def blocked_client(*args, **kwargs):
        pytest.fail("테스트 중 실제 AI 클라이언트 생성이 시도되었습니다.")

    # 실제 OpenAI 클라이언트 생성 차단
    monkeypatch.setattr(llm_client, "OpenAI", blocked_client)

    # 로컬 .env 파일에 의한 테스트 환경 오염 방지
    monkeypatch.setattr(llm_client, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(llm_provider, "load_dotenv", lambda *a, **k: None)

    # 테스트용 기본 실행 모드
    monkeypatch.setenv("AI_MODE", "mock")

    # 실제 인증 정보 대신 테스트용 값 사용
    monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
