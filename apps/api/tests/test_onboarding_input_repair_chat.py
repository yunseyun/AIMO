"""Exercise the deployed input path with stubbed LLM output and real HTTP/DB."""
import json
from uuid import uuid4

import pytest

from app.agents.goal_schemas import GoalSettingState, GoalCandidate, GoalQuestionResponse
from app.agents.goal_setting import BazeGoalSettingLLM
from app.agents.planner import BazePlannerLLM
from app.agents.mock_goal_onboarding import MockGoalOnboardingLLM, MockPlannerOnboardingLLM
from app.config import Settings, get_settings
from app.main import app
from tests.conftest import USER_A, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth
from tests.test_integrated_chat import action, integrated, ref, send

pytestmark = pytest.mark.anyio
WEEKS = ("2026-12-28", "2027-01-04")


def _simulate_optional_time_question(monkeypatch):
    """Use the real-mode route and a model that deliberately asks for the optional field."""
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode="real", enable_integrated_chat=True,
    )
    mock = MockGoalOnboardingLLM()
    def fake_goal(self, messages):
        payload = json.loads(messages[1]["content"])
        if "previous_state" in payload and payload["user_message"] == "기한: 미정":
            previous = GoalSettingState.model_validate_json(json.dumps(payload["previous_state"]))
            c = GoalCandidate.model_validate({**previous.candidates[0].model_dump(), "deadline_status":"undecided"})
            state = GoalSettingState(candidates=[c])
            return GoalQuestionResponse(content="이 목표에 참고할 주간 가용 시간은?",
                state=state, candidate_id=c.candidate_id, field="weekly_available_minutes").model_dump_json()
        return mock.generate(messages)
    monkeypatch.setattr(BazeGoalSettingLLM, "generate", fake_goal)
    monkeypatch.setattr(BazePlannerLLM, "generate", lambda self, messages: MockPlannerOnboardingLLM().generate(messages))


async def _semester(api):
    r = await api.post("/chat/start", headers=auth(USER_A), json={"request_id":str(uuid4())})
    assert r.status_code == 200, r.text
    cid = r.json()["conversation_id"]
    card = ref(await send(api,cid,"겨울방학 2026-12-28일부터 2027-2-28일까지"), "semester_card")
    assert card["end_date"] == "2027-02-28"
    await action(api,cid,"confirm_semester_draft",card["draft_id"])
    return cid


async def _goal(api, cid):
    await send(api,cid,"목표: 백준 골드 티어 달성")
    await send(api,cid,"완료 기준: 백준 골드 5 이상")
    return await send(api,cid,"기한: 미정")


async def _load(api, week):
    r = await api.get("/load",params={"week_start":week},headers=auth(USER_A))
    assert r.status_code == 200,r.text
    return r.json()


async def test_confirmed_weeks_skip_model_optional_availability_question(integrated, monkeypatch):
    api,_ = integrated
    _simulate_optional_time_question(monkeypatch)
    cid = await _semester(api)
    for week in WEEKS:
        r = await api.put("/availability",headers=auth(USER_A),json={
            "week_start":week,"available_minutes":2400,"source":"user"})
        assert r.status_code == 200,r.text
    result = await _goal(api,cid)
    card = ref(result,"goal_card")
    assert card["confirmable"] and card["goals"][0]["title"] == "백준 골드 티어 달성"
    assert "가용 시간 확인:" not in result["content"]
    assert (await api.get("/goals",headers=auth(USER_A))).json() == []
    await action(api,cid,"confirm_goal_draft",card["draft_id"])
    assert len((await api.get("/goals",headers=auth(USER_A))).json()) == 1


@pytest.mark.parametrize("answer,minutes", [
    ("40시간",2400), ("평일 하루 5시간, 주말 하루 8시간",2460),
])
async def test_ambiguous_duration_preserves_pending_week_and_resumes(integrated, monkeypatch, answer, minutes):
    api,_ = integrated
    _simulate_optional_time_question(monkeypatch)
    cid = await _semester(api)
    r = await api.put("/availability-pattern",headers=auth(USER_A),
                      json={"weekday_minutes":300,"weekend_minutes":450})
    assert r.status_code == 200,r.text
    result = await _goal(api,cid)
    assert "가용 시간 확인: 2026-12-28" in result["content"] and "2400분" in result["content"]
    scoped = await send(api,cid,"목표에 쓸 수 있는 시간 평일 5시간 주말 8시간이야")
    assert "가용 시간 확인: 2026-12-28" in scoped["content"] and "목표별 참고 시간과 전체 가용 시간은 달라요" in scoped["content"]
    r = await send(api,cid,"평일 5시간 주말 8시간이야")
    assert "가용 시간 확인: 2026-12-28" in r["content"] and "하루 기준인지" in r["content"]
    assert not r["ui_blocks"]
    load = await _load(api,WEEKS[0])
    assert load["available_minutes"] == 2400 and not load["availability_confirmed"]
    r = await send(api,cid,answer)
    assert "가용 시간 확인: 2027-01-04" in r["content"] and f"{minutes}분을 확정" in r["content"]
    load = await _load(api,WEEKS[0])
    assert load["available_minutes"] == minutes and load["availability_confirmed"]
    card = ref(await send(api,cid,"설정대로"),"goal_card")
    assert card["confirmable"]
    load = await _load(api,WEEKS[1])
    assert load["availability_confirmed"]
    assert (await api.get("/goals",headers=auth(USER_A))).json() == []
    await action(api,cid,"confirm_goal_draft",card["draft_id"])
    assert len((await api.get("/goals",headers=auth(USER_A))).json()) == 1
