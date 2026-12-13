
"""실제 서비스 백엔드 조회 Tool 테스트."""

from datetime import date

import pytest

from app.agents.async_bridge import run_sync_agent
from app.agents.tools.real_tools import get_weekly_tasks
from app.models import User, Semester, Goal, Task
from app.schemas.task import TaskOut

from tests.conftest import USER_A, USER_B

from unittest.mock import Mock

from app.agents.orchestrator import AgentOrchestrator

from app.agents.schemas import (
    MessageResponse,
    ToolCall,
    ToolCallResponse,
)

from app.agents.tools import (
    create_mock_registry,
    create_real_registry,
    ToolExecutor,
)


pytestmark = pytest.mark.anyio

WEEK_START = "2026-12-14"


# ==================================================
# 1. 테스트용 데이터 생성
# ==================================================

@pytest.fixture
async def seeded_tasks(db):

    async with db.begin():

        db.add_all([
            User(id=USER_A),
            User(id=USER_B),
        ])
        await db.flush()

        semesters = [
            Semester(
                user_id=user_id,
                name="2026-2",
                start_date=date(2026, 9, 1),
                end_date=date(2026, 12, 31),
            )
            for user_id in (USER_A, USER_B)
        ]

        db.add_all(semesters)
        await db.flush()

        goals = [
            Goal(
                user_id=user_id,
                semester_id=semester.id,
                title="테스트 목표",
            )
            for user_id, semester in zip(
                (USER_A, USER_B), semesters
            )
        ]

        db.add_all(goals)
        await db.flush()

        db.add_all([
            Task(
                goal_id=goals[0].id,
                title="논문 읽기",
                est_minutes=60,
                week_start=date(2026, 12, 14),
                status="todo",
                progress_percent=0,
            ),
            Task(
                goal_id=goals[0].id,
                title="프로젝트 개발",
                est_minutes=120,
                week_start=date(2026, 12, 14),
                status="partial",
                progress_percent=50,
            ),
            Task(
                goal_id=goals[0].id,
                title="자료 조사",
                est_minutes=30,
                week_start=date(2026, 12, 14),
                status="done",
                progress_percent=100,
            ),
            Task(
                goal_id=goals[0].id,
                title="다른 주 작업",
                est_minutes=90,
                week_start=date(2026, 12, 21),
            ),
            Task(
                goal_id=goals[0].id,
                title="미배정 작업",
                est_minutes=30,
                week_start=None,
            ),
            Task(
                goal_id=goals[1].id,
                title="다른 사용자 작업",
                est_minutes=45,
                week_start=date(2026, 12, 14),
            ),
        ])


# ==================================================
# 2. 실제 주간 작업 조회 및 스키마 검증
# ==================================================

async def test_get_weekly_tasks_from_db(
    db,
    seeded_tasks,
):

    result = await run_sync_agent(
        get_weekly_tasks,
        db=db,
        user_id=USER_A,
        week_start=WEEK_START,
    )

    assert result["mock"] is False
    assert result["week_start"] == WEEK_START

    tasks = result["tasks"]

    assert len(tasks) == 3

    assert {task["title"] for task in tasks} == {
        "논문 읽기",
        "프로젝트 개발",
        "자료 조사",
    }

    # 공통 스키마 일치 여부 검증
    for task in tasks:

        validated = TaskOut.model_validate(task)

        assert task == validated.model_dump(mode="json")
        assert "est_minutes" in task
        assert "estimate_minutes" not in task
        assert task["week_start"] == WEEK_START

    tasks_by_title = {
        task["title"]: task for task in tasks
    }

    assert tasks_by_title["논문 읽기"]["est_minutes"] == 60
    assert tasks_by_title["프로젝트 개발"]["progress_percent"] == 50

    assert result["total_minutes"] == 210
    assert result["remaining_minutes"] == 120


# ==================================================
# 3. 사용자별 데이터 분리 검증
# ==================================================

async def test_get_weekly_tasks_only_own_data(
    db,
    seeded_tasks,
):

    result = await run_sync_agent(
        get_weekly_tasks,
        db=db,
        user_id=USER_B,
        week_start=WEEK_START,
    )

    assert len(result["tasks"]) == 1

    assert (
        result["tasks"][0]["title"]
        == "다른 사용자 작업"
    )

    assert result["total_minutes"] == 45
    assert result["remaining_minutes"] == 45


# ==================================================
# 4. 작업이 없는 주차 조회 검증
# ==================================================

async def test_get_weekly_tasks_empty_week(
    db,
    seeded_tasks,
):

    result = await run_sync_agent(
        get_weekly_tasks,
        db=db,
        user_id=USER_A,
        week_start="2026-12-07",
    )

    assert result["tasks"] == []
    assert result["total_minutes"] == 0
    assert result["remaining_minutes"] == 0
    assert result["mock"] is False


# ==================================================
# 5. Real Registry 등록 및 공통 스키마 검증
# ==================================================

async def test_real_registry_tools(db):

    registry = create_real_registry(
        db=db,
        authenticated_user_id=USER_A,
    )

    mock_registry = create_mock_registry()

    assert len(registry.list_tools()) == 1

    assert registry.contains("get_weekly_tasks")

    assert not registry.contains(
        "set_weekly_availability"
    )

    assert not registry.contains(
        "apply_plan_change"
    )

    # Mock과 Real의 Function Calling 스키마 일치
    assert (
        registry.get_function_schemas()
        == mock_registry.get_function_schemas()
    )


# ==================================================
# 6. Agent부터 실제 DB까지 연결 검증
# ==================================================

async def test_agent_with_real_registry(
    db,
    seeded_tasks,
):

    registry = create_real_registry(
        db=db,
        authenticated_user_id=USER_A,
    )

    # LLM API만 Mock 처리
    llm = Mock(spec=["select", "summarize"])

    llm.select.return_value = ToolCallResponse(
        tool_calls=[
            ToolCall(
                call_id="call_001",
                name="get_weekly_tasks",
                arguments={
                    "week_start": WEEK_START,
                },
            )
        ]
    )

    llm.summarize.return_value = MessageResponse(
        content="이번 주 작업을 조회했어요."
    )

    agent = AgentOrchestrator(
        llm=llm,
        registry=registry,
    )

    response = await run_sync_agent(
        agent.run,
        "이번 주 할 일 알려줘",
        user_id=USER_A,
    )

    assert isinstance(response, MessageResponse)

    assert response.content == (
        "이번 주 작업을 조회했어요."
    )

    # LLM에게 전달된 실제 조회 결과 확인
    llm.summarize.assert_called_once()

    results = llm.summarize.call_args.args[1]

    assert len(results) == 1
    assert results[0].status == "success"

    data = results[0].data

    assert data["mock"] is False
    assert len(data["tasks"]) == 3
    assert data["total_minutes"] == 210
    assert data["remaining_minutes"] == 120


# ==================================================
# 7. 다른 사용자로 실행하는 경우 차단
# ==================================================

async def test_real_registry_user_mismatch(
    db,
    seeded_tasks,
):

    registry = create_real_registry(
        db=db,
        authenticated_user_id=USER_A,
    )

    executor = ToolExecutor(registry)

    call = ToolCall(
        call_id="call_001",
        name="get_weekly_tasks",
        arguments={
            "week_start": WEEK_START,
        },
    )

    result = await run_sync_agent(
        executor.execute,
        call,
        user_id=USER_B,
    )

    assert result.status == "error"
    assert result.data is None


# ==================================================
# 8. LLM의 사용자 ID 변경 시도 차단
# ==================================================

async def test_real_registry_forbidden_user_argument(
    db,
):

    registry = create_real_registry(
        db=db,
        authenticated_user_id=USER_A,
    )

    executor = ToolExecutor(registry)

    call = ToolCall(
        call_id="call_001",
        name="get_weekly_tasks",
        arguments={
            "week_start": WEEK_START,
            "user_id": USER_B,
        },
    )

    result = await run_sync_agent(
        executor.execute,
        call,
        user_id=USER_A,
    )

    assert result.status == "error"
    assert result.error.code == "INVALID_ARGUMENTS"
    assert result.data is None


# ==================================================
# 9. 아직 연동하지 않은 변경 도구 실행 차단
# ==================================================

@pytest.mark.parametrize(
    "tool_name, arguments",
    [
        (
            "set_weekly_availability",
            {
                "week_start": WEEK_START,
                "available_minutes": 240,
            },
        ),
        (
            "apply_plan_change",
            {
                "proposal_id": 1,
            },
        ),
    ],
)
async def test_real_registry_blocks_write_tools(
    db,
    tool_name,
    arguments,
):

    registry = create_real_registry(
        db=db,
        authenticated_user_id=USER_A,
    )

    executor = ToolExecutor(registry)

    call = ToolCall(
        call_id="call_001",
        name=tool_name,
        arguments=arguments,
    )

    result = await run_sync_agent(
        executor.execute,
        call,
        user_id=USER_A,
    )

    assert result.status == "error"
    assert result.error.code == "UNKNOWN_TOOL"
    assert result.data is None
