from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./aimo.db"
    cors_origins: str = "*"
    enable_dev_routes: bool = False

    # Supabase 인증. SUPABASE_URL은 JWKS(비대칭 서명 키) 조회와 발급자(iss) 검증에,
    # SUPABASE_JWT_SECRET은 HS256(레거시 공유 시크릿) 서명 검증에 쓴다.
    supabase_url: str = ""
    supabase_jwt_secret: str = ""

    # AI API 설정 (B2)
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = ""

    # AI 실행 모드 (mock 또는 real)
    ai_mode: str = "mock"

    # 주간 부하 계산의 여유 비율(%). 배정 한도 = floor(가용 분 × (1 − 비율/100)). MVP 확정값 20 (S-03 8번)
    planning_buffer_percent: int = 20

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def async_database_url(self) -> str:
        """앱(AsyncSession)용 URL. .env에는 드라이버 없이 적어도 된다."""
        return _with_driver(self.database_url, sqlite="sqlite+aiosqlite", postgres="postgresql+psycopg")

    @property
    def sync_database_url(self) -> str:
        """Alembic 마이그레이션용 동기 URL."""
        return _with_driver(self.database_url, sqlite="sqlite", postgres="postgresql+psycopg")


def _with_driver(url: str, *, sqlite: str, postgres: str) -> str:
    scheme, sep, rest = url.partition("://")
    if not sep:
        return url
    base = scheme.split("+", 1)[0]
    if base == "sqlite":
        return f"{sqlite}://{rest}"
    if base in ("postgres", "postgresql"):
        return f"{postgres}://{rest}"
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
