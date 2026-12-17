"""QA-03 regression on real API/isolated test SQLite, no provider calls."""
import pytest
from tests.conftest import USER_A, auth
from tests.test_replan_chat import replan_api, set_time, card, proposal
from tests.test_task_chat import seed, send

pytestmark = pytest.mark.anyio


async def test_hold_keeps_proposal_pending_and_no_task_change(replan_api):
    task = (await seed(replan_api, USER_A, '코딩'))[0]
    await set_time(replan_api, 240)
    r = await send(replan_api, '코딩 미뤄줘')
    pid = card(r)
    before = (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()
    r = await send(replan_api, '조정안 승인하지 마', r.json()['conversation_id'])
    assert r.status_code == 200 and '승인하지 않았어요' in r.json()['content']
    assert (await proposal(replan_api,pid))['status']=='pending'
    assert (await replan_api.get(f"/tasks/{task['id']}", headers=auth(USER_A))).json()==before
