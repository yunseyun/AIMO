from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.models import Goal, Milestone, Semester, Task, User

pytestmark = pytest.mark.anyio

USER_ID = "00000000-0000-0000-0000-000000000001"


async def _seed(db):
    user = User(id=USER_ID, name="테스터")
    semester = Semester(user=user, name="2026-2", start_date=date(2026, 9, 1), end_date=date(2026, 12, 20))
    goal = Goal(user=user, semester=semester, title="포트폴리오 프로젝트 완성")
    milestone = Milestone(goal=goal, title="프로젝트 기획 확정", month_index=1)
    db.add_all([user, semester, goal, milestone])
    await db.commit()
    return user, semester, goal, milestone


async def test_full_chain_and_defaults(db):
    user, _, goal, milestone = await _seed(db)
    db.add_all([
        Task(goal_id=goal.id, milestone_id=milestone.id, title="주제 후보 3개 정리", est_minutes=60,
             week_start=date(2026, 11, 23)),
        Task(goal_id=goal.id, title="참고 자료 모으기", est_minutes=30),
    ])
    await db.commit()
    milestone_id = milestone.id
    db.expire_all()

    user = await db.get(User, USER_ID)
    goal = (await db.execute(select(Goal).options(selectinload(Goal.tasks)))).scalar_one()
    milestone = await db.get(Milestone, milestone_id)
    tasks = {t.title: t for t in goal.tasks}

    assert user.plan_version == 0
    assert goal.status == "active"
    assert goal.deadline is None  # 마감 미정은 NULL 유지
    assert goal.created_at is not None
    assert milestone.status == "todo"
    linked, loose = tasks["주제 후보 3개 정리"], tasks["참고 자료 모으기"]
    assert linked.status == "todo" and linked.progress_percent == 0
    assert linked.milestone_id == milestone.id
    assert loose.milestone_id is None and loose.week_start is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": "finished"},
        {"progress_percent": 101},
        {"progress_percent": -1},
        {"est_minutes": -10},
    ],
)
async def test_task_check_constraints(db, kwargs):
    _, _, goal, _ = await _seed(db)
    db.add(Task(goal_id=goal.id, title="x", **{"est_minutes": 30, **kwargs}))
    with pytest.raises(IntegrityError):
        await db.commit()


@pytest.mark.parametrize("status", ["todo", "partial", "done", "postponed", "skipped"])
async def test_task_valid_statuses(db, status):
    _, _, goal, _ = await _seed(db)
    db.add(Task(goal_id=goal.id, title="x", est_minutes=30, status=status))
    await db.commit()


async def test_semester_end_before_start_rejected(db):
    db.add(User(id=USER_ID))
    await db.commit()
    db.add(Semester(user_id=USER_ID, name="잘못", start_date=date(2026, 12, 1), end_date=date(2026, 11, 1)))
    with pytest.raises(IntegrityError):
        await db.commit()


async def test_milestone_month_index_must_be_positive(db):
    _, _, goal, _ = await _seed(db)
    db.add(Milestone(goal_id=goal.id, title="x", month_index=0))
    with pytest.raises(IntegrityError):
        await db.commit()


async def test_goal_requires_existing_semester(db):
    db.add(User(id=USER_ID))
    await db.commit()
    db.add(Goal(user_id=USER_ID, semester_id=999, title="x"))
    with pytest.raises(IntegrityError):
        await db.commit()
