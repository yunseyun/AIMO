from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.planning import (
    AvailabilityIn, AvailabilityOut, AvailabilityPatternIn, AvailabilityPatternOut, LoadOut,
)
from app.services import planning_service
from app.utils.time import this_monday_kst

router = APIRouter(tags=["planning"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("/load", response_model=LoadOut)
async def get_load(
    user_id: CurrentUserId,
    db: Db,
    week_start: Annotated[date | None, Query(description="조회할 주의 월요일. 생략 시 이번 주")] = None,
):
    return await planning_service.get_load(db, user_id, week_start or this_monday_kst())


@router.put("/availability", response_model=AvailabilityOut)
async def put_availability(data: AvailabilityIn, user_id: CurrentUserId, db: Db):
    return await planning_service.set_availability(
        db, user_id, data.week_start or this_monday_kst(), data.available_minutes, data.source
    )


@router.post("/availability/{week_start}/confirm", response_model=AvailabilityOut)
async def confirm_availability(week_start: date, user_id: CurrentUserId, db: Db):
    return await planning_service.confirm_availability(db, user_id, week_start)


@router.post("/availability/{week_start}/undo", response_model=AvailabilityOut)
async def undo_availability(week_start: date, user_id: CurrentUserId, db: Db):
    return await planning_service.undo_availability(db, user_id, week_start)


@router.get("/availability-pattern", response_model=AvailabilityPatternOut)
async def get_pattern(user_id: CurrentUserId, db: Db):
    return await planning_service.get_pattern(db, user_id)


@router.put("/availability-pattern", response_model=AvailabilityPatternOut)
async def put_pattern(data: AvailabilityPatternIn, user_id: CurrentUserId, db: Db):
    return await planning_service.put_pattern(db, user_id, data.weekday_minutes, data.weekend_minutes)
