from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.memory import MemoryOut, MemoryUpdate
from app.services import memory_service

router = APIRouter(prefix="/memories", tags=["memories"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[MemoryOut])
async def list_memories(user_id: CurrentUserId, db: Db):
    return await memory_service.list_memories(db, user_id)


@router.patch("/{memory_id}", response_model=MemoryOut)
async def update_memory(memory_id: int, data: MemoryUpdate, user_id: CurrentUserId, db: Db):
    return await memory_service.update_memory(db, user_id, memory_id, data)


@router.post("/{memory_id}/confirm", response_model=MemoryOut)
async def confirm_memory(memory_id: int, user_id: CurrentUserId, db: Db):
    return await memory_service.confirm_memory(db, user_id, memory_id)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: int, user_id: CurrentUserId, db: Db):
    await memory_service.delete_memory(db, user_id, memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
