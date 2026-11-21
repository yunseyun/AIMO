from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import get_current_user_id
from app.schemas import GoalCreate, GoalOut, RoadmapOut
from app.services import goal_service

router = APIRouter(prefix="/goals", tags=["goals"])


@router.post("", response_model=GoalOut, status_code=201)
def create_goal(data: GoalCreate, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return goal_service.create_goal(db, user_id, data)


@router.get("", response_model=list[GoalOut])
def list_goals(db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return goal_service.list_goals(db, user_id)


@router.get("/{goal_id}", response_model=GoalOut)
def get_goal(goal_id: int, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return goal_service.get_goal(db, user_id, goal_id)


@router.get("/{goal_id}/roadmap", response_model=RoadmapOut)
def get_roadmap(goal_id: int, db: Session = Depends(get_db), user_id: int = Depends(get_current_user_id)):
    return goal_service.get_roadmap(db, user_id, goal_id)
