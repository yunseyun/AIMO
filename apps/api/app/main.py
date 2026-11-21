from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db.session import Base, engine
from app.routers import dev, goals, health, proposals, tasks


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 데모용 간이 방식. 정식 단계에서는 Alembic 마이그레이션으로 교체
    import app.models  # noqa: F401  (모델 등록)

    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="AIMO API", lifespan=lifespan)

origins = [o.strip() for o in settings.cors_origins.split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(goals.router)
app.include_router(tasks.router)
app.include_router(proposals.router)
if settings.enable_dev_routes:
    app.include_router(dev.router)
    # 시연용 화면 (apps/api/demo). 운영에서는 dev 라우트와 함께 꺼진다
    app.mount("/demo", StaticFiles(directory=Path(__file__).parent.parent / "demo", html=True), name="demo")
