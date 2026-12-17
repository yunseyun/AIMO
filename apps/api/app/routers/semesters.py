from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.semester import SemesterCreate, SemesterOut, SemesterUpdate
from app.services import semester_service

router = APIRouter(prefix="/semesters", tags=["semesters"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=SemesterOut, status_code=status.HTTP_201_CREATED)
async def create_semester(data: SemesterCreate, user_id: CurrentUserId, db: Db):
    return await semester_service.create_semester(db, user_id, data)


@router.get("", response_model=list[SemesterOut])
async def list_semesters(user_id: CurrentUserId, db: Db):
    return await semester_service.list_semesters(db, user_id)


@router.get("/current", response_model=SemesterOut)
async def get_current_semester(user_id: CurrentUserId, db: Db):
    return await semester_service.get_current_semester(db, user_id)


@router.patch("/{semester_id}", response_model=SemesterOut)
async def update_semester(semester_id: int, data: SemesterUpdate, user_id: CurrentUserId, db: Db):
    return await semester_service.update_semester(db, user_id, semester_id, data)
