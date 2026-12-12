"""개발 전용 라우트. ENABLE_DEV_ROUTES=true일 때만 등록된다 (운영 비활성)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.services import dev_service
from app.services.dev_service import SeedResult

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/seed", response_model=SeedResult)
async def seed(user_id: CurrentUserId, db: Annotated[AsyncSession, Depends(get_db)]):
    """요청한 사용자의 데이터를 지우고 고정 시나리오로 다시 만든다."""
    return await dev_service.seed(db, user_id)
