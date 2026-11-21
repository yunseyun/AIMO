from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 로컬 기본값은 SQLite. Supabase 연결 시 .env에 postgresql://... 로 교체
    database_url: str = "sqlite:///./aimo.db"
    cors_origins: str = "*"  # 배포 후 Vercel 도메인으로 제한
    enable_dev_routes: bool = True  # /dev/seed, /dev/reset (데모용)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
