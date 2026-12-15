"""Real 분기에서 모델만 대체: DB와 기존 승인 API는 실제 실행."""
import json
import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.main import app
from app.models import ChangeProposal
from app.agents.planner import BazePlannerLLM
from app.agents.llm_client import LLMError
from app.services import replan_chat_service
from tests.conftest import USER_A, USER_B, TEST_SUPABASE_URL, TEST_JWT_SECRET, auth
from tests.test_task_chat import seed, send
from tests.test_replan_chat import replan_api, card, proposal, load, set_time, WEEK

pytestmark = pytest.mark.anyio


@pytest.fixture
async def adjuster_api(replan_api):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None,
        supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode='real', enable_replan_chat=True, enable_task_chat=True)
    return replan_api


async def test_real_recommends_owned_candidate_and_requires_approval(adjuster_api, monkeypatch):
    tasks = await seed(adjuster_api, USER_A, '코딩', '발표', minutes=120)
    other = await seed(adjuster_api, USER_B, '다른 사용자', minutes=120)
    def generate(self, messages):
        payload = json.loads(messages[1]['content'])
        assert {t['task_id'] for t in payload['tasks']} == {t['id'] for t in tasks}
        assert other[0]['id'] not in {t['task_id'] for t in payload['tasks']}
        return json.dumps({'task_ids': [tasks[1]['id']]})
    monkeypatch.setattr(BazePlannerLLM, 'generate', generate)
    r = await send(adjuster_api, '이번 주 가용 시간: 2시간')
    pid = card(r)
    assert (await proposal(adjuster_api, pid))['changes'] == [{'task_id': tasks[1]['id'], 'action': 'postpone'}]
    assert (await load(adjuster_api))['remaining_minutes'] == 240
    assert (await adjuster_api.post(f'/proposals/{pid}/approve', headers=auth(USER_A))).status_code == 200
    assert (await load(adjuster_api))['remaining_minutes'] == 120


@pytest.mark.parametrize('failure', ['foreign', 'llm'])
async def test_failed_recommendation_keeps_availability_but_no_proposal(adjuster_api, monkeypatch, session_factory, failure):
    await seed(adjuster_api, USER_A, '코딩', '발표', minutes=120)
    other = await seed(adjuster_api, USER_B, '다른 작업')
    def generate(self, messages):
        if failure == 'llm':
            raise LLMError('test')
        return json.dumps({'task_ids': [other[0]['id']]})
    monkeypatch.setattr(BazePlannerLLM, 'generate', generate)
    r = await send(adjuster_api, '이번 주 가용 시간: 2시간')
    assert r.status_code == 200, r.text
    assert not r.json()['ui_blocks'] and '안전한 AI 조정안' in r.json()['content']
    assert (await load(adjuster_api))['available_minutes'] == 120
    assert (await load(adjuster_api))['remaining_minutes'] == 240
    async with session_factory() as db:
        assert not (await db.execute(select(ChangeProposal))).scalars().all()


async def test_stale_context_does_not_create_proposal(adjuster_api, monkeypatch, session_factory):
    tasks = await seed(adjuster_api, USER_A, '코딩', '발표', minutes=120)
    monkeypatch.setattr(BazePlannerLLM, 'generate', lambda self, messages: json.dumps({'task_ids': [tasks[0]['id']]}))
    original = replan_chat_service._adjuster_context
    calls = 0
    async def changed(*args, **kwargs):
        nonlocal calls
        from dataclasses import replace
        ctx = await original(*args, **kwargs)
        calls += 1
        if calls == 2:
            return replace(ctx, tasks=(replace(ctx.tasks[0], title='변경된 작업'), *ctx.tasks[1:]))
        return ctx
    monkeypatch.setattr(replan_chat_service, '_adjuster_context', changed)
    r = await send(adjuster_api, '이번 주 가용 시간: 2시간')
    assert r.status_code == 200, r.text
    assert not r.json()['ui_blocks'] and '최신 계획' in r.json()['content']
    assert (await load(adjuster_api))['available_minutes'] == 120
    async with session_factory() as db:
        assert not (await db.execute(select(ChangeProposal))).scalars().all()
