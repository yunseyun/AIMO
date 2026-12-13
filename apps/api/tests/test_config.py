import pytest

from app.config import Settings


@pytest.mark.parametrize(
    ("url", "async_url", "sync_url"),
    [
        ("sqlite:///./aimo.db", "sqlite+aiosqlite:///./aimo.db", "sqlite:///./aimo.db"),
        ("postgresql://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgres://u:p@h:6543/db", "postgresql+psycopg://u:p@h:6543/db", "postgresql+psycopg://u:p@h:6543/db"),
        ("postgresql+psycopg2://u:p@h/db", "postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ],
)
def test_database_url_drivers(url, async_url, sync_url):
    s = Settings(database_url=url)
    assert s.async_database_url == async_url
    assert s.sync_database_url == sync_url


def test_cors_origins_parsed_from_comma_list():
    s = Settings(cors_origins="https://a.vercel.app, https://b.vercel.app,")
    assert s.cors_origin_list == ["https://a.vercel.app", "https://b.vercel.app"]


def test_ai_settings_defaults(monkeypatch):
    """AI 환경변수가 없어도 기본 설정으로 실행할 수 있는지 검증한다."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("AI_MODE", raising=False)

    s = Settings(_env_file=None)

    assert s.openai_api_key == ""
    assert s.openai_base_url == ""
    assert s.openai_model == ""
    assert s.ai_mode == "mock"


def test_ai_settings_from_environment(monkeypatch):
    """AI 환경변수를 공통 Settings에서 정상적으로 읽는지 검증한다."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("AI_MODE", "real")

    s = Settings(_env_file=None)

    assert s.openai_api_key == "test-api-key"
    assert s.openai_base_url == "https://example.invalid"
    assert s.openai_model == "test-model"
    assert s.ai_mode == "real"


def test_ai_settings_from_env_file(tmp_path, monkeypatch):
    """공통 Settings가 .env 파일의 AI 설정을 읽는지 검증한다."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("AI_MODE", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "OPENAI_API_KEY=test-api-key\n"
        "OPENAI_BASE_URL=https://example.invalid\n"
        "OPENAI_MODEL=test-model\n"
        "AI_MODE=real\n",
        encoding="utf-8",
    )

    s = Settings(_env_file=env_file)

    assert s.openai_api_key == "test-api-key"
    assert s.openai_base_url == "https://example.invalid"
    assert s.openai_model == "test-model"
    assert s.ai_mode == "real"
