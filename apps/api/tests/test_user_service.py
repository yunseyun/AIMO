import pytest
from sqlalchemy import func, select

from app.models import User
from app.repositories import user_repository
from app.services import user_service

pytestmark = pytest.mark.anyio

USER_ID = "8f14e45f-ceea-467a-9575-3f2a1b6c7d8e"


async def test_ensure_user_tolerates_concurrent_creation(session_factory, monkeypatch):
    # 다른 요청이 먼저 행을 만든 상황: 조회 시점엔 없었지만 INSERT 시 PK 충돌
    async with session_factory() as s, s.begin():
        s.add(User(id=USER_ID))

    async def stale_get(db, user_id):
        return None

    monkeypatch.setattr(user_repository, "get_user", stale_get)
    async with session_factory() as s:
        await user_service.ensure_user(s, USER_ID)

    async with session_factory() as s:
        assert (await s.execute(select(func.count()).select_from(User))).scalar_one() == 1
