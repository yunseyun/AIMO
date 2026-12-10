import uuid
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_db
from app.services import user_service

SUPABASE_AUDIENCE = "authenticated"
_ASYMMETRIC_ALGS = ("ES256", "RS256")

_bearer = HTTPBearer(auto_error=False)


class AuthError(Exception):
    pass


@lru_cache
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    # 공개 키는 캐시하고, 모르는 kid가 오면 다시 조회한다
    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600)


def _signing_key(token: str, alg: str, settings: Settings) -> Any:
    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise AuthError("HS256 secret not configured")
        return settings.supabase_jwt_secret
    if alg in _ASYMMETRIC_ALGS:
        if not settings.supabase_url:
            raise AuthError("SUPABASE_URL not configured")
        jwks_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return _jwks_client(jwks_url).get_signing_key_from_jwt(token).key
    raise AuthError(f"unsupported alg {alg}")


def decode_supabase_token(token: str, settings: Settings) -> str:
    """Supabase 액세스 토큰을 검증하고 `sub`(사용자 UUID)를 돌려준다. 실패 시 AuthError."""
    try:
        alg = jwt.get_unverified_header(token).get("alg", "")
        key = _signing_key(token, alg, settings)
        issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None
        claims = jwt.decode(
            token,
            key,
            algorithms=[alg],
            audience=SUPABASE_AUDIENCE,
            issuer=issuer,
            options={"require": ["exp", "sub", "aud"]},
        )
        return str(uuid.UUID(claims["sub"]))
    except AuthError:
        raise
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as e:
        raise AuthError(str(e)) from e


async def get_current_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    """인증된 사용자 ID. 인증이 필요한 라우트는 `Depends(get_current_user_id)`를 쓴다."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("로그인이 필요합니다.")
    try:
        # JWKS 조회는 동기 네트워크 호출이라 스레드에서 실행한다
        user_id = await run_in_threadpool(decode_supabase_token, credentials.credentials, settings)
    except AuthError:
        raise _unauthorized("인증 정보가 올바르지 않거나 만료되었습니다. 다시 로그인해 주세요.") from None
    await user_service.ensure_user(db, user_id)
    return user_id


CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
