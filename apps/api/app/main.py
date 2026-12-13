from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.errors import AffectedConflictError
from app.routers import (
    chat, conversations, dev, goals, health, me, memories, milestones, planning, progress, proposals, reviews, rewards,
    semesters, tasks,
)


async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """422도 공통 오류 형식 {"detail": "메시지"}로 반환한다."""
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    msg = first.get("msg", "").removeprefix("Value error, ")
    detail = f"입력 값이 올바르지 않습니다. ({loc}: {msg})" if loc else f"입력 값이 올바르지 않습니다. ({msg})"
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": detail})


async def _affected_conflict(_request: Request, exc: AffectedConflictError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": exc.detail, "affected": exc.affected})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="AIMO API")

    origins = settings.cors_origin_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        # 와일드카드 origin에서는 자격 증명 허용 불가 (브라우저 CORS 규칙)
        allow_credentials="*" not in origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(AffectedConflictError, _affected_conflict)

    app.include_router(health.router)
    app.include_router(me.router)
    app.include_router(semesters.router)
    app.include_router(goals.router)
    app.include_router(milestones.router)
    app.include_router(tasks.router)
    app.include_router(planning.router)
    app.include_router(progress.router)
    app.include_router(proposals.router)
    app.include_router(memories.router)
    app.include_router(conversations.router)
    app.include_router(chat.router)
    app.include_router(rewards.router)
    app.include_router(reviews.router)
    if settings.enable_dev_routes:
        app.include_router(dev.router)
    return app


app = create_app()
