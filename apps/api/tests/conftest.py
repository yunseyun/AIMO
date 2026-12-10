from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import enable_sqlite_foreign_keys


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def session_factory(tmp_path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """테스트마다 새 SQLite 파일 DB (외래 키 검사 활성)."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    enable_sqlite_foreign_keys(engine.sync_engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def db(session_factory) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


# ---- API 테스트용: 실제 앱 + 테스트 DB + HS256 테스트 토큰 ----
import time  # noqa: E402

import httpx  # noqa: E402
import jwt  # noqa: E402

from app.config import Settings, get_settings  # noqa: E402
from app.db.session import get_db  # noqa: E402

TEST_SUPABASE_URL = "https://example-project.supabase.co"
TEST_JWT_SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"
USER_A = "8f14e45f-ceea-467a-9575-3f2a1b6c7d8e"
USER_B = "c9f0f895-fb98-4b91-9f7e-0a1b2c3d4e5f"


def auth(user_id: str) -> dict:
    now = int(time.time())
    token = jwt.encode(
        {"sub": user_id, "aud": "authenticated", "iss": f"{TEST_SUPABASE_URL}/auth/v1", "iat": now, "exp": now + 3600},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def api(session_factory) -> AsyncIterator[httpx.AsyncClient]:
    from app.main import app

    async def _db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_settings] = lambda: Settings(
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET
    )
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            yield c
    finally:
        app.dependency_overrides.clear()
