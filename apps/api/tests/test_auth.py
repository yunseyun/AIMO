import time
import uuid

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from sqlalchemy import func, select

from app import deps
from app.config import Settings, get_settings
from app.db.session import get_db
from app.deps import CurrentUserId
from app.models import User

pytestmark = pytest.mark.anyio

SUPABASE_URL = "https://example-project.supabase.co"
SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"
USER_ID = "8f14e45f-ceea-467a-9575-3f2a1b6c7d8e"


def make_token(*, key=SECRET, alg="HS256", headers=None, **overrides) -> str:
    now = int(time.time())
    claims = {
        "sub": USER_ID,
        "aud": "authenticated",
        "iss": f"{SUPABASE_URL}/auth/v1",
        "role": "authenticated",
        "iat": now,
        "exp": now + 3600,
        **overrides,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=alg, headers=headers)


@pytest.fixture
def settings():
    return Settings(supabase_url=SUPABASE_URL, supabase_jwt_secret=SECRET)


@pytest.fixture
async def client(session_factory, settings):
    app = FastAPI()

    @app.get("/whoami")
    async def whoami(user_id: CurrentUserId):
        return {"user_id": user_id}

    async def _db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_settings] = lambda: settings
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _user_count(session_factory) -> int:
    async with session_factory() as s:
        return (await s.execute(select(func.count()).select_from(User))).scalar_one()


async def test_valid_hs256_token_returns_user_and_creates_row_once(client, session_factory):
    for _ in range(2):
        res = await client.get("/whoami", headers=bearer(make_token()))
        assert res.status_code == 200
        assert res.json() == {"user_id": USER_ID}
    assert await _user_count(session_factory) == 1
    async with session_factory() as s:
        user = await s.get(User, USER_ID)
        assert user.plan_version == 0


async def test_valid_es256_token_via_jwks(client, monkeypatch):
    private_key = ec.generate_private_key(ec.SECP256R1())

    class FakeJWKClient:
        def get_signing_key_from_jwt(self, token):
            assert jwt.get_unverified_header(token)["kid"] == "key-1"
            return jwt.PyJWK.from_dict(
                {**jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key(), as_dict=True),
                 "kid": "key-1", "alg": "ES256"}
            )

    seen_urls = []

    def fake_jwks_client(url):
        seen_urls.append(url)
        return FakeJWKClient()

    monkeypatch.setattr(deps, "_jwks_client", fake_jwks_client)
    token = make_token(key=private_key, alg="ES256", headers={"kid": "key-1"})
    res = await client.get("/whoami", headers=bearer(token))
    assert res.status_code == 200
    assert res.json() == {"user_id": USER_ID}
    assert seen_urls == [f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json"]


async def test_missing_header_401(client):
    res = await client.get("/whoami")
    assert res.status_code == 401
    assert res.json() == {"detail": "로그인이 필요합니다."}
    assert res.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(lambda: make_token(key="wrong-secret-wrong-secret-wrong-secret-00"), id="bad-signature"),
        pytest.param(lambda: make_token(exp=int(time.time()) - 10), id="expired"),
        pytest.param(lambda: make_token(aud="anon"), id="wrong-audience"),
        pytest.param(lambda: make_token(iss="https://other.supabase.co/auth/v1"), id="wrong-issuer"),
        pytest.param(lambda: make_token(sub=None), id="no-sub"),
        pytest.param(lambda: make_token(sub="not-a-uuid"), id="sub-not-uuid"),
        pytest.param(lambda: make_token(exp=None), id="no-exp"),
        pytest.param(lambda: jwt.encode({"sub": USER_ID}, None, algorithm="none"), id="alg-none"),
        pytest.param(lambda: "garbage", id="malformed"),
    ],
)
async def test_invalid_tokens_401(client, session_factory, token):
    res = await client.get("/whoami", headers=bearer(token()))
    assert res.status_code == 401
    assert "detail" in res.json()
    assert await _user_count(session_factory) == 0


async def test_non_bearer_scheme_401(client):
    res = await client.get("/whoami", headers={"Authorization": f"Basic {make_token()}"})
    assert res.status_code == 401


async def test_hs256_rejected_when_secret_not_configured(client, settings):
    settings.supabase_jwt_secret = ""
    res = await client.get("/whoami", headers=bearer(make_token()))
    assert res.status_code == 401


def test_sub_is_normalized_uuid(settings):
    upper = str(uuid.UUID(USER_ID)).upper()
    assert deps.decode_supabase_token(make_token(sub=upper), settings) == USER_ID
