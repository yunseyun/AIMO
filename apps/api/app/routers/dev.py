from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import seed_service

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/seed")
def seed(db: Session = Depends(get_db)):
    """데모 데이터로 전체 초기화. 시연 직전 리셋용."""
    return seed_service.seed_demo(db)


@router.post("/reset")
def reset(db: Session = Depends(get_db)):
    """데모 유저만 남기고 전체 초기화. 목표 설정 장면부터 시연할 때 쓴다."""
    return seed_service.reset_demo(db)
