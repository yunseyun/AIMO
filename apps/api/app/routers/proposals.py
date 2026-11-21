from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import get_current_user_id
from app.schemas import ChangeLogOut, ProposalCreate, ProposalOut
from app.services import proposal_service

router = APIRouter(prefix="/proposals", tags=["proposals"])


@router.post("", response_model=ProposalOut, status_code=201)
def create_proposal(data: ProposalCreate, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    """조정안 생성(pending). 승인 전에는 계획이 바뀌지 않는다."""
    return proposal_service.create_proposal(db, user_id, data)


@router.get("/{proposal_id}", response_model=ProposalOut)
def get_proposal(proposal_id: int, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return proposal_service.get_proposal(db, user_id, proposal_id)


@router.post("/{proposal_id}/approve", response_model=ProposalOut)
def approve(proposal_id: int, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return proposal_service.approve(db, user_id, proposal_id)


@router.post("/{proposal_id}/reject", response_model=ProposalOut)
def reject(proposal_id: int, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return proposal_service.reject(db, user_id, proposal_id)


@router.get("/{proposal_id}/logs", response_model=list[ChangeLogOut])
def logs(proposal_id: int, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return proposal_service.list_change_logs(db, user_id, proposal_id)
