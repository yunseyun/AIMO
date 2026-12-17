from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.config import Settings, get_settings
from app.deps import CurrentUserId
from app.schemas.review import ReviewCreate, ReviewOut, SemesterReviewOut
from app.services import review_service, reflector_service
from app.utils.time import this_monday_kst

router = APIRouter(prefix="/reviews", tags=["reviews"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.post("/weekly", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def create_weekly_review(data: ReviewCreate, response: Response, user_id: CurrentUserId, db: Db,
                               settings: Annotated[Settings, Depends(get_settings)]):
    week = data.week_start or this_monday_kst()
    if settings.enable_review_chat:
        review, created = await reflector_service.create_reflection(db, user_id, week, settings)
    else:
        review, created = await review_service.create_weekly_review(db, user_id, week)
    if not created:
        response.status_code = status.HTTP_200_OK
    return review


@router.get("/weekly", response_model=ReviewOut)
async def get_weekly_review(
    user_id: CurrentUserId,
    db: Db,
    week: Annotated[date | None, Query(description="조회할 주의 월요일. 생략 시 이번 주")] = None,
):
    return await review_service.get_weekly_review(db, user_id, week or this_monday_kst())


@router.get("/semester", response_model=SemesterReviewOut)
async def get_semester_review(
    user_id: CurrentUserId,
    db: Db,
    semester_id: Annotated[int | None, Query(description="조회할 학기. 생략 시 오늘이 속한 학기")] = None,
):
    return await review_service.get_semester_review(db, user_id, semester_id)
