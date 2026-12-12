from collections.abc import AsyncIterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

_url = get_settings().async_database_url
# Supabase 풀러 트랜잭션 모드(6543)는 prepared statement를 지원하지 않는다 (S-03 12번)
_connect_args = {"prepare_threshold": None} if _url.startswith("postgresql") else {}

engine = create_async_engine(_url, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def enable_sqlite_foreign_keys(sync_engine) -> None:
    """SQLite는 기본적으로 외래 키를 검사하지 않는다."""

    @event.listens_for(sync_engine, "connect")
    def _fk_on(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


if _url.startswith("sqlite"):
    enable_sqlite_foreign_keys(engine.sync_engine)


async def get_db() -> AsyncIterator[AsyncSession]:
    """요청 단위 세션. 트랜잭션은 서비스 함수가 `async with db.begin()`으로 연다."""
    async with SessionLocal() as db:
        yield db
