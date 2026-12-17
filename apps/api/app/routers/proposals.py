from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.deps import CurrentUserId
from app.schemas.proposal import ChangeLogOut, ProposalCreate, ProposalDecision, ProposalHistoryItem, ProposalOut
from app.services import proposal_service
from app.utils.time import this_monday_kst

router = APIRouter(prefix="/proposals", tags=["proposals"])
Db = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=ProposalOut, status_code=status.HTTP_201_CREATED)
async def create_proposal(data: ProposalCreate, user_id: CurrentUserId, db: Db):
    return await proposal_service.create_proposal(db, user_id, data.week_start or this_monday_kst(), data)


@router.get("", response_model=list[ProposalHistoryItem])
async def list_proposals(
    user_id: CurrentUserId,
    db: Db,
    status_: Annotated[Literal["pending", "approved", "rejected", "reverted"] | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """전체 변경 이력 (최신순)."""
    return await proposal_service.list_proposals(db, user_id, status=status_, limit=limit)


@router.get("/{proposal_id}", response_model=ProposalOut)
async def get_proposal(proposal_id: int, user_id: CurrentUserId, db: Db):
    return await proposal_service.get_proposal(db, user_id, proposal_id)


@router.post("/{proposal_id}/approve", response_model=ProposalDecision)
async def approve(proposal_id: int, user_id: CurrentUserId, db: Db):
    return await proposal_service.approve(db, user_id, proposal_id)


@router.post("/{proposal_id}/reject", response_model=ProposalDecision)
async def reject(proposal_id: int, user_id: CurrentUserId, db: Db):
    return await proposal_service.reject(db, user_id, proposal_id)


@router.get("/{proposal_id}/logs", response_model=list[ChangeLogOut])
async def list_logs(proposal_id: int, user_id: CurrentUserId, db: Db):
    return await proposal_service.list_logs(db, user_id, proposal_id)


@router.post("/{proposal_id}/revert", response_model=ProposalDecision)
async def revert(proposal_id: int, user_id: CurrentUserId, db: Db):
    return await proposal_service.revert(db, user_id, proposal_id)
