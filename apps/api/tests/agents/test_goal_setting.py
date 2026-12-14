"""목표 설정 실행 모듈 테스트. 실제 API를 호출하지 않는다."""

import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.agents import goal_setting
from app.agents.goal_schemas import (
    GoalCandidate, GoalDraftResponse, GoalQuestionResponse, GoalSettingState,
)
from app.agents.goal_setting import (
    BazeGoalSettingLLM, GoalSettingService, InvalidGoalLLMResponse,
    parse_goal_setting_response,
)
from app.agents.llm_client import LLMError
from app.agents.schemas import ErrorResponse


REFERENCE_DATE = date(2026, 12, 4)


@pytest.fixture(autouse=True)
def block_real_client(monkeypatch):
    def blocked():
        pytest.fail("실제 AI 클라이언트 호출 금지")
    monkeypatch.setattr(goal_setting, "get_client", blocked)


def question_json(*, multiple=False):
    candidates = [{"candidate_id": "candidate-1", "title": "토익 850점"}]
    if multiple:
        candidates.append({"candidate_id": "candidate-2", "title": "프로젝트 완성"})
    return json.dumps({
        "type": "goal_question", "content": "목표 기한은 언제야?",
        "state": {"candidates": candidates},
        "candidate_id": "candidate-1", "field": "deadline",
    }, ensure_ascii=False)


def draft_json():
    return json.dumps({
        "type": "goal_draft", "content": "목표 초안을 확인해 줘.",
        "drafts": [{"candidate_id": "candidate-1", "title": "토익 850점",
                    "completion_criteria": "공식 시험 850점 이상",
                    "deadline": "2026-12-31", "deadline_status": "specified",
                    "status": "pending"}],
    }, ensure_ascii=False)


def run(service, message="토익 공부하고 싶어", **kwargs):
    return service.run(message, kwargs.pop("state", GoalSettingState()),
                       reference_date=REFERENCE_DATE, **kwargs)


@pytest.mark.parametrize("multiple", [False, True])
def test_goal_question(multiple):
    llm = Mock()
    llm.generate.return_value = question_json(multiple=multiple)
    result = run(GoalSettingService(llm))
    assert isinstance(result, GoalQuestionResponse)
    assert len(result.state.candidates) == (2 if multiple else 1)
    assert result.field == "deadline"
    llm.generate.assert_called_once()


def test_goal_draft():
    llm = Mock()
    llm.generate.return_value = draft_json()
    result = run(GoalSettingService(llm))
    assert isinstance(result, GoalDraftResponse)
    assert result.drafts[0].deadline == date(2026, 12, 31)
    assert result.drafts[0].status == "pending"


@pytest.mark.parametrize("raw", ["{invalid", "[]", '{"type":"unknown"}', '```json\n{}\n```'])
def test_invalid_json_or_schema(raw):
    with pytest.raises(ValidationError):
        parse_goal_setting_response(raw)


@pytest.mark.parametrize("raw", ["", "   ", None, 42])
def test_empty_or_non_text(raw):
    with pytest.raises(InvalidGoalLLMResponse):
        parse_goal_setting_response(raw)


def test_retry_success():
    llm = Mock()
    llm.generate.side_effect = ["invalid", question_json()]
    result = run(GoalSettingService(llm))
    assert isinstance(result, GoalQuestionResponse)
    assert llm.generate.call_count == 2
    first, second = [call.args[0] for call in llm.generate.call_args_list]
    assert first[1] == second[1]
    assert second[0]["content"] == first[0]["content"] + goal_setting.RETRY_INSTRUCTION


def test_retry_exhausted():
    llm = Mock()
    llm.generate.return_value = "invalid"
    result = run(GoalSettingService(llm))
    assert isinstance(result, ErrorResponse)
    assert result.code == "INVALID_LLM_RESPONSE"
    assert llm.generate.call_count == 2


def test_api_error_no_retry():
    llm = Mock()
    llm.generate.side_effect = LLMError("private API error")
    result = run(GoalSettingService(llm))
    assert result.code == "LLM_REQUEST_ERROR"
    assert "private" not in result.message
    llm.generate.assert_called_once()


def test_api_error_after_invalid_response():
    llm = Mock()
    llm.generate.side_effect = ["invalid", LLMError("API error")]
    assert run(GoalSettingService(llm)).code == "LLM_REQUEST_ERROR"
    assert llm.generate.call_count == 2


@pytest.mark.parametrize("message", ["", "   ", 123])
def test_invalid_message(message):
    llm = Mock()
    assert run(GoalSettingService(llm), message).code == "INVALID_MESSAGE"
    llm.generate.assert_not_called()


def test_invalid_context():
    llm = Mock()
    assert run(GoalSettingService(llm), state={}).code == "INVALID_USER_CONTEXT"
    llm.generate.assert_not_called()


def test_previous_question_forwarded():
    previous = parse_goal_setting_response(question_json())
    llm = Mock()
    llm.generate.return_value = draft_json()
    result = run(GoalSettingService(llm), "12월 31일까지", state=previous.state,
                 previous_question=previous)
    payload = json.loads(llm.generate.call_args.args[0][1]["content"])
    assert payload["previous_question"]["field"] == "deadline"
    assert payload["previous_state"]["candidates"][0]["candidate_id"] == "candidate-1"
    assert isinstance(result, GoalDraftResponse)


def test_mismatched_question_context():
    llm = Mock()
    previous = parse_goal_setting_response(question_json())
    result = run(GoalSettingService(llm), previous_question=previous)
    assert result.code == "INVALID_USER_CONTEXT"
    llm.generate.assert_not_called()


@pytest.fixture
def fake_client(monkeypatch):
    client = Mock()
    monkeypatch.setattr(goal_setting, "get_client", lambda: client)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    return client


def test_baze_request(fake_client):
    fake_client.responses.create.return_value = SimpleNamespace(
        status="completed", output=[], output_text=question_json())
    result = run(GoalSettingService(BazeGoalSettingLLM()))
    assert isinstance(result, GoalQuestionResponse)
    kwargs = fake_client.responses.create.call_args.kwargs
    assert kwargs["model"] == "test-model"
    assert set(kwargs) == {"model", "input"}
    assert kwargs["input"][0]["role"] == "developer"
    fake_client.close.assert_called_once()


@pytest.mark.parametrize("status", ["incomplete", "failed", None])
def test_baze_invalid_status(fake_client, status):
    fake_client.responses.create.return_value = SimpleNamespace(
        status=status, output=[], output_text=question_json())
    with pytest.raises(InvalidGoalLLMResponse):
        BazeGoalSettingLLM().generate([])
    fake_client.close.assert_called_once()


def test_baze_tool_call_rejected(fake_client):
    fake_client.responses.create.return_value = SimpleNamespace(
        status="completed", output=[SimpleNamespace(type="function_call")],
        output_text=question_json())
    with pytest.raises(InvalidGoalLLMResponse):
        BazeGoalSettingLLM().generate([])
    fake_client.close.assert_called_once()


def test_baze_refusal_rejected(fake_client):
    fake_client.responses.create.return_value = SimpleNamespace(
        status="completed", output=[SimpleNamespace(type="message", content=[
            SimpleNamespace(type="refusal")])], output_text="")
    with pytest.raises(InvalidGoalLLMResponse):
        BazeGoalSettingLLM().generate([])
    fake_client.close.assert_called_once()


def test_baze_missing_model(fake_client, monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL")
    with pytest.raises(LLMError):
        BazeGoalSettingLLM().generate([])
    fake_client.responses.create.assert_not_called()
    fake_client.close.assert_called_once()


def test_baze_client_closed_on_failure(fake_client):
    fake_client.responses.create.side_effect = LLMError("API error")
    assert run(GoalSettingService(BazeGoalSettingLLM())).code == "LLM_REQUEST_ERROR"
    fake_client.close.assert_called_once()


def test_baze_empty_output(fake_client):
    fake_client.responses.create.return_value = SimpleNamespace(
        status="completed", output=[], output_text="")
    with pytest.raises(InvalidGoalLLMResponse):
        BazeGoalSettingLLM().generate([])
    fake_client.close.assert_called_once()
