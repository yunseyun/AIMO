from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.semester import SemesterCreate, SemesterOut
from app.services import semester_service

router = APIRouter(prefix="/semesters", tags=["semesters"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=SemesterOut, status_code=status.HTTP_201_CREATED)
async def create_semester(data: SemesterCreate, user_id: CurrentUserId, db: Db):
    return await semester_service.create_semester(db, user_id, data)


@router.get("/current", response_model=SemesterOut)
async def get_current_semester(user_id: CurrentUserId, db: Db):
    return await semester_service.get_current_semester(db, user_id)
