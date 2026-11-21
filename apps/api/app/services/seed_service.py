"""데모/테스트용 고정 시나리오 데이터 (기획서 11.2 기준)."""
from sqlalchemy.orm import Session

from app.db.session import Base
from app.deps import DEMO_USER_ID
from app.models import User
from app.schemas import GoalCreate, MilestoneIn, TaskIn
from app.services import goal_service, planning_service


def reset_all(db: Session) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()


def reset_demo(db: Session) -> dict:
    """전체 초기화 후 데모 유저만 남긴다. 목표 설정부터 시연할 때 쓴다."""
    reset_all(db)
    db.add(User(id=DEMO_USER_ID, name="데모 사용자"))
    db.commit()
    return {"user_id": DEMO_USER_ID}


def seed_demo(db: Session) -> dict:
    """전체 초기화 후 데모 유저·가용 시간 8h·포트폴리오 목표를 넣는다."""
    reset_demo(db)
    planning_service.set_availability(db, DEMO_USER_ID, 480)  # 주 8시간

    goal = goal_service.create_goal(
        db,
        DEMO_USER_ID,
        GoalCreate(
            title="포트폴리오 프로젝트 완성",
            description="이번 학기 안에 시연 가능한 포트폴리오 프로젝트를 완성한다",
            completion_criteria="시연 가능한 데모 + 소개 자료",
            milestones=[
                MilestoneIn(title="주제·범위 확정", month_index=1),
                MilestoneIn(title="핵심 기능 구현", month_index=2),
                MilestoneIn(title="피드백과 개선", month_index=3),
                MilestoneIn(title="결과 정리·발표 자료", month_index=4),
            ],
            tasks=[
                TaskIn(title="주제 후보 3개 정리", est_minutes=60, milestone_index=0, done_criteria="후보 3개와 장단점 메모"),
                TaskIn(title="유사 서비스 2개 조사", est_minutes=90, milestone_index=0, done_criteria="비교 메모 1장"),
                TaskIn(title="핵심 기능 1개 구현", est_minutes=150, milestone_index=1, done_criteria="로컬에서 동작하는 기능 1개"),
            ],
        ),
    )
    return {"user_id": DEMO_USER_ID, "goal_id": goal.id}
