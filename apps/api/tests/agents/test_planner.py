
"""Planner 서비스 테스트. 실제 API를 호출하지 않는다."""

import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agents import planner

from app.agents.goal_schemas import GoalDraft

from app.agents.llm_client import LLMError

from app.agents.planner import (
    BazePlannerLLM,
    InvalidPlannerLLMResponse,
    PlannerService,
    PLANNER_RETRY_INSTRUCTION,
)

from app.agents.planner_schemas import (
    PlannerClarificationResponse,
    PlannerDraftResponse,
    PlannerRequest,
    WeeklyPlanningContext,
)

from app.agents.schemas import ErrorResponse


# ==================================================
# 1. 실제 API 호출 차단
# ==================================================

@pytest.fixture(autouse=True)
def block_real_client(monkeypatch):

    def blocked():
        pytest.fail("실제 AI API 호출 금지")

    monkeypatch.setattr(
        planner,
        "get_client",
        blocked,
    )


# ==================================================
# 2. 공통 테스트 입력
# ==================================================

@pytest.fixture
def request_data():

    return PlannerRequest(
        goals=[
            GoalDraft(
                candidate_id="candidate-1",
                title="프로젝트 완성",
                completion_criteria="데모 완성",
                deadline_status="undecided",
                priority="높음",
            )
        ],
        semester_start=date(2026, 9, 1),
        semester_end=date(2026, 12, 31),
        reference_date=date(2026, 11, 25),
        weekly_context=[
            WeeklyPlanningContext(
                week_start=date(2026, 11, 23),
                available_minutes=480,
                availability_confirmed=True,
                remaining_minutes=120,
            ),
            WeeklyPlanningContext(
                week_start=date(2026, 11, 30),
                available_minutes=360,
                availability_confirmed=True,
                remaining_minutes=0,
            ),
        ],
    )


def draft_json(
    *,
    candidate_id="candidate-1",
    week_start="2026-11-23",
    est_minutes=60,
):

    return json.dumps(
        {
            "type": "planner_draft",
            "plans": [
                {
                    "candidate_id": candidate_id,
                    "milestones": [
                        {
                            "title": "기획 확정",
                            "month_index": 1,
                            "completion_criteria": "명세 작성",
                        }
                    ],
                    "tasks": [
                        {
                            "title": "주제 조사",
                            "est_minutes": est_minutes,
                            "done_criteria": "후보 3개 작성",
                            "milestone_index": 0,
                            "week_start": week_start,
                        }
                    ],
                }
            ],
            "confirmation_items": [],
            "notes": [],
        },
        ensure_ascii=False,
    )


# ==================================================
# 3. 정상 계획 및 확인 질문
# ==================================================

def test_valid_draft(request_data):

    llm = Mock()

    llm.generate.return_value = draft_json()

    result = PlannerService(llm).run(request_data)

    assert isinstance(result, PlannerDraftResponse)

    assert result.plans[0].tasks[0].est_minutes == 60

    assert result.plans[0].candidate_id == "candidate-1"

    llm.generate.assert_called_once()


def test_clarification(request_data):

    llm = Mock()

    llm.generate.return_value = json.dumps({
        "type": "planner_clarification",
        "content": "계획 범위를 조금 더 확인해 주세요.",
    })

    result = PlannerService(llm).run(request_data)

    assert isinstance(
        result,
        PlannerClarificationResponse,
    )

    llm.generate.assert_called_once()


# ==================================================
# 4. 잘못된 응답과 재시도
# ==================================================

@pytest.mark.parametrize(
    "invalid_response",
    [
        "{invalid",
        "",
        None,
        draft_json(est_minutes="60"),
        draft_json(candidate_id="wrong-id"),
        draft_json(week_start="2026-12-07"),
    ],
)
def test_retry_success(
    request_data,
    invalid_response,
):

    llm = Mock()

    llm.generate.side_effect = [
        invalid_response,
        draft_json(),
    ]

    result = PlannerService(llm).run(request_data)

    assert isinstance(result, PlannerDraftResponse)

    assert llm.generate.call_count == 2

    first, second = [
        call.args[0]
        for call in llm.generate.call_args_list
    ]

    # 사용자 입력 데이터는 변경되지 않는다.
    assert first[1] == second[1]

    # 두 번째 호출에만 재시도 지시가 추가된다.
    assert second[0]["content"] == (
        first[0]["content"]
        + PLANNER_RETRY_INSTRUCTION
    )


def test_retry_exhausted(request_data):

    llm = Mock()

    llm.generate.return_value = "invalid"

    result = PlannerService(llm).run(request_data)

    assert isinstance(result, ErrorResponse)

    assert result.code == "INVALID_LLM_RESPONSE"

    assert llm.generate.call_count == 2


# ==================================================
# 5. API 호출 오류
# ==================================================

def test_api_error_no_retry(request_data):

    llm = Mock()

    llm.generate.side_effect = LLMError(
        "private API error"
    )

    result = PlannerService(llm).run(request_data)

    assert isinstance(result, ErrorResponse)

    assert result.code == "LLM_REQUEST_ERROR"

    assert "private" not in result.message

    llm.generate.assert_called_once()


def test_api_error_after_invalid_response(
    request_data,
):

    llm = Mock()

    llm.generate.side_effect = [
        "invalid",
        LLMError("API error"),
    ]

    result = PlannerService(llm).run(request_data)

    assert result.code == "LLM_REQUEST_ERROR"

    assert llm.generate.call_count == 2


# ==================================================
# 6. 입력 데이터 검증
# ==================================================

def test_invalid_request():

    llm = Mock()

    result = PlannerService(llm).run({})

    assert result.code == "INVALID_USER_CONTEXT"

    llm.generate.assert_not_called()


def test_mutated_request(request_data):

    llm = Mock()

    request_data.weekly_context.clear()

    result = PlannerService(llm).run(request_data)

    assert result.code == "INVALID_USER_CONTEXT"

    llm.generate.assert_not_called()


# ==================================================
# 7. BAZE 호출 어댑터 검증
# ==================================================

@pytest.fixture
def fake_client(monkeypatch):

    client = Mock()

    monkeypatch.setattr(
        planner,
        "get_client",
        lambda: client,
    )

    monkeypatch.setenv(
        "OPENAI_MODEL",
        "test-model",
    )

    return client


def test_baze_request(fake_client):

    fake_client.responses.create.return_value = (
        SimpleNamespace(
            status="completed",
            output=[],
            output_text=draft_json(),
        )
    )

    messages = [
        {
            "role": "user",
            "content": "계획 생성",
        }
    ]

    result = BazePlannerLLM().generate(messages)

    assert result == draft_json()

    fake_client.responses.create.assert_called_once_with(
        model="test-model",
        input=messages,
    )

    fake_client.close.assert_called_once()


@pytest.mark.parametrize(
    "response",
    [
        SimpleNamespace(
            status="incomplete",
            output=[],
            output_text="partial",
        ),
        SimpleNamespace(
            status="completed",
            output=[
                SimpleNamespace(type="function_call")
            ],
            output_text="",
        ),
        SimpleNamespace(
            status="completed",
            output=[
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(type="refusal")
                    ],
                )
            ],
            output_text="",
        ),
        SimpleNamespace(
            status="completed",
            output=[],
            output_text="",
        ),
    ],
)
def test_invalid_baze_output(
    fake_client,
    response,
):

    fake_client.responses.create.return_value = (
        response
    )

    with pytest.raises(InvalidPlannerLLMResponse):

        BazePlannerLLM().generate([])

    fake_client.close.assert_called_once()


def test_missing_model(fake_client, monkeypatch):

    monkeypatch.delenv(
        "OPENAI_MODEL",
        raising=False,
    )

    with pytest.raises(LLMError):

        BazePlannerLLM().generate([])

    fake_client.responses.create.assert_not_called()

    fake_client.close.assert_called_once()
