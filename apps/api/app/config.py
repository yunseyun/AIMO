from functools import lru_cache

from pydantic import model_validator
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
    # B2 목표 대화 실험용. 학기/확정 서비스 연결 전에는 기본 경로를 유지한다.
    enable_goal_chat: bool = False
    # 학기 수집 실험 경로. 확정 저장과 프론트 연결 전 기본 비활성화.
    enable_semester_onboarding: bool = False
    # 작업 조회·명시적 실행 보고 실험 경로. 재계획 승인은 별도 기능.
    enable_task_chat: bool = False
    # 명시적 재계획 요청 및 카드 생성 실험 경로.
    enable_replan_chat: bool = False
    enable_memory_chat: bool = False
    enable_review_chat: bool = False
    # 후속 질문 원장 마이그레이션 및 프론트 연동 후 활성화한다.
    enable_onboarding_followup: bool = False

    # 모든 채팅 개선 경로를 함께 시험할 때만 사용. 기본값은 기존 계약 유지.
    enable_integrated_chat: bool = False

    @model_validator(mode="after")
    def enable_chat_suite(self):
        if self.enable_integrated_chat:
            self.enable_goal_chat = True
            self.enable_semester_onboarding = True
            self.enable_task_chat = True
            self.enable_replan_chat = True
            self.enable_memory_chat = True
            self.enable_review_chat = True
            self.enable_onboarding_followup = True
        return self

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
