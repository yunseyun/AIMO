import httpx
import pytest

from app.config import Settings, get_settings
from app.db.session import get_db
from app.main import create_app
from tests.conftest import TEST_JWT_SECRET, TEST_SUPABASE_URL, USER_A, USER_B, auth

pytestmark = pytest.mark.anyio


@pytest.fixture
async def dev_api(session_factory):
    settings = Settings(supabase_url=TEST_SUPABASE_URL, supabase_jwt_secret=TEST_JWT_SECRET, enable_dev_routes=True)
    app = create_app(settings)

    async def _db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_settings] = lambda: settings
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_dev_routes_disabled_by_default():
    """운영 기본값(ENABLE_DEV_ROUTES=false)에서는 경로 자체가 없다."""
    assert Settings.model_fields["enable_dev_routes"].default is False
    app = create_app(Settings(_env_file=None))
    assert "/dev/seed" not in set(app.openapi()["paths"])
    assert "/dev/seed" in set(create_app(Settings(_env_file=None, enable_dev_routes=True)).openapi()["paths"])


async def test_seed_requires_auth(dev_api):
    assert (await dev_api.post("/dev/seed")).status_code == 401


async def test_seed_scenario(dev_api):
    h = auth(USER_A)
    res = await dev_api.post("/dev/seed", headers=h)
    assert res.status_code == 200
    seed = res.json()
    week = seed["week_start"]

    # 현재 학기·목표·월별 결과물 4개
    assert (await dev_api.get("/semesters/current", headers=h)).json()["id"] == seed["semester_id"]
    rm = (await dev_api.get(f"/goals/{seed['goal_id']}/roadmap", headers=h)).json()
    assert rm["goal"]["title"] == "포트폴리오 프로젝트 완성"
    assert [m["title"] for m in rm["milestones"]] == ["주제 확정", "기능 구현", "개선", "발표 자료"]

    # 이번 주 작업: 조사 50%, 코딩 미완료
    tasks = {t["title"]: t for t in (await dev_api.get("/tasks", params={"week_start": week}, headers=h)).json()}
    assert (tasks["유사 서비스 조사"]["status"], tasks["유사 서비스 조사"]["progress_percent"]) == ("partial", 50)
    assert tasks["핵심 기능 코딩"]["status"] == "todo"

    # 8시간 → 팀플로 4시간: S-03 시나리오 수치
    load = (await dev_api.get("/load", params={"week_start": week}, headers=h)).json()
    assert (load["available_minutes"], load["availability_source"], load["remaining_minutes"],
            load["overload_minutes"], load["over_available_minutes"], load["load_status"]) == (
        240, "chat", 255, 63, 15, "needs_adjustment")

    # 명시적 선호
    mems = (await dev_api.get("/memories", headers=h)).json()
    assert [(m["kind"], m["content"]) for m in mems] == [("stated", "코딩은 짧게 나눠서 추천해 줘")]

    # 바로 재계획 시연 가능: 발표 자료 목차를 미루는 조정안 → 승인 → 165분
    pid = (await dev_api.post("/proposals", json={"week_start": week, "reason": "4시간으로 줄어듦", "changes": [
        {"task_id": tasks["발표 자료 목차"]["id"], "action": "postpone"}]}, headers=h)).json()["id"]
    assert (await dev_api.post(f"/proposals/{pid}/approve", headers=h)).status_code == 200
    assert (await dev_api.get("/load", params={"week_start": week}, headers=h)).json()["remaining_minutes"] == 165

    # 가용 시간 실행 취소 → 8시간 복원
    assert (await dev_api.post(f"/availability/{week}/undo", headers=h)).json()["available_minutes"] == 480


async def test_reseed_resets_and_keeps_other_users(dev_api):
    await dev_api.post("/dev/seed", headers=auth(USER_B))
    b_goals = (await dev_api.get("/goals", headers=auth(USER_B))).json()

    first = (await dev_api.post("/dev/seed", headers=auth(USER_A))).json()
    # 시드 데이터를 바꿔 놓아도
    await dev_api.post(f"/tasks/{first['task_ids']['핵심 기능 코딩']}/progress", json={"status": "done"}, headers=auth(USER_A))
    second = (await dev_api.post("/dev/seed", headers=auth(USER_A)))
    assert second.status_code == 200
    second = second.json()

    assert len((await dev_api.get("/goals", headers=auth(USER_A))).json()) == 1
    assert (await dev_api.get(f"/tasks/{second['task_ids']['핵심 기능 코딩']}", headers=auth(USER_A))).json()["status"] == "todo"
    assert len((await dev_api.get("/memories", headers=auth(USER_A))).json()) == 1
    # 다른 사용자 데이터는 그대로
    assert (await dev_api.get("/goals", headers=auth(USER_B))).json() == b_goals


async def test_reseed_clears_conversations(dev_api, session_factory):
    from app.schemas.conversation import MessageCreate
    from app.services import conversation_service

    seed = (await dev_api.post("/dev/seed", headers=auth(USER_A))).json()
    p = (await dev_api.post("/proposals", json={"week_start": seed["week_start"], "reason": "r",
                                                "changes": [{"task_id": seed["task_ids"]["핵심 기능 코딩"], "action": "postpone"}]},
                            headers=auth(USER_A))).json()
    async with session_factory() as s:
        cid = (await conversation_service.start_conversation(s, USER_A)).id
    async with session_factory() as s:
        await conversation_service.add_message(s, USER_A, cid, MessageCreate(role="user", content="조정해 줘"))
    async with session_factory() as s:
        await conversation_service.set_pending_proposal(s, USER_A, cid, p["id"])

    assert (await dev_api.post("/dev/seed", headers=auth(USER_A))).status_code == 200
    assert (await dev_api.get("/conversations", headers=auth(USER_A))).json() == []
