"""Regression for the date range sent from the deployed chat."""
from uuid import uuid4

import pytest

from tests.conftest import USER_A, auth
from tests.test_integrated_chat import action, integrated, ref, send, status

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("message", (
    "겨울방학 2026-12-28일부터 2027-2-28일까지",
    "겨울방학 2026-12-28부터 2027-2-28",
))
async def test_complete_range_creates_pending_card_and_confirms(integrated, message):
    api, _ = integrated
    started = await api.post("/chat/start", headers=auth(USER_A), json={"request_id": str(uuid4())})
    assert started.status_code == 200, started.text
    cid = started.json()["conversation_id"]
    card = ref(await send(api, cid, message), "semester_card")
    assert card["name"] == "겨울방학"
    assert card["start_date"] == "2026-12-28"
    assert card["end_date"] == "2027-02-28"
    assert card["status"] == "pending"
    assert (await status(api, cid, card["draft_id"]))["status"] == "pending"
    assert (await api.get("/semesters", headers=auth(USER_A))).json() == []
    saved = ref(await action(api, cid, "confirm_semester_draft", card["draft_id"]), "semester_card")
    semesters = (await api.get("/semesters", headers=auth(USER_A))).json()
    assert len(semesters) == 1
    assert semesters[0]["id"] == saved["semester_id"]
    assert semesters[0]["end_date"] == "2027-02-28"
