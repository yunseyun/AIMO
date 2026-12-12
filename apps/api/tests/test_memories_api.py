import pytest

from app.schemas.memory import MemoryCreate
from app.services import memory_service
from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio

STATED = MemoryCreate(kind="stated", content="코딩은 30분 단위로 나눠서 추천해 줘", scope="코딩 작업",
                      source="user_message", evidence=[{"message_id": 21}], sample_size=1)
INFERRED = MemoryCreate(kind="inferred", content="평일 저녁에 실행률이 높음", scope=None,
                        source="progress_pattern", evidence=[{"event_id": 3}, {"event_id": 7}], sample_size=6)


@pytest.fixture
async def mems(api, session_factory):
    await api.get("/memories", headers=auth(USER_A))  # User 행 생성
    await api.get("/memories", headers=auth(USER_B))
    async with session_factory() as s:
        a = await memory_service.create_memory(s, USER_A, STATED)
    async with session_factory() as s:
        b = await memory_service.create_memory(s, USER_A, INFERRED)
    return {"stated": a.id, "inferred": b.id}


async def _usable(session_factory, uid=USER_A):
    async with session_factory() as s:
        return [m.id for m in await memory_service.list_usable_memories(s, uid)]


async def test_list_matches_spec_shape(api, mems):
    res = await api.get("/memories", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json()[0] == {
        "id": mems["stated"], "kind": "stated", "content": "코딩은 30분 단위로 나눠서 추천해 줘", "scope": "코딩 작업",
        "source": "user_message", "evidence": [{"message_id": 21}], "sample_size": 1, "status": "active",
        "last_confirmed_at": None,
    }
    assert [m["kind"] for m in res.json()] == ["stated", "inferred"]


async def test_inferred_not_used_until_confirmed(api, mems, session_factory):
    assert await _usable(session_factory) == [mems["stated"]]
    res = await api.post(f"/memories/{mems['inferred']}/confirm", json={}, headers=auth(USER_A))
    assert res.status_code == 200 and res.json()["last_confirmed_at"] is not None
    assert await _usable(session_factory) == [mems["stated"], mems["inferred"]]


async def test_off_kept_in_list_but_not_used(api, mems, session_factory):
    res = await api.patch(f"/memories/{mems['stated']}", json={"status": "off"}, headers=auth(USER_A))
    assert res.status_code == 200 and res.json()["status"] == "off"
    assert [m["id"] for m in (await api.get("/memories", headers=auth(USER_A))).json()] == [mems["stated"], mems["inferred"]]
    assert await _usable(session_factory) == []
    await api.patch(f"/memories/{mems['stated']}", json={"status": "active"}, headers=auth(USER_A))
    assert await _usable(session_factory) == [mems["stated"]]


async def test_off_inferred_even_if_confirmed_not_used(api, mems, session_factory):
    await api.post(f"/memories/{mems['inferred']}/confirm", headers=auth(USER_A))
    await api.patch(f"/memories/{mems['inferred']}", json={"status": "off"}, headers=auth(USER_A))
    assert mems["inferred"] not in await _usable(session_factory)


async def test_edit_content_and_scope(api, mems):
    res = await api.patch(f"/memories/{mems['stated']}", json={"content": "코딩은 45분 단위로 나눠 줘", "scope": "코딩 작업"},
                          headers=auth(USER_A))
    assert res.status_code == 200
    assert (res.json()["content"], res.json()["kind"], res.json()["status"]) == ("코딩은 45분 단위로 나눠 줘", "stated", "active")
    res = await api.patch(f"/memories/{mems['stated']}", json={"scope": None}, headers=auth(USER_A))
    assert res.json()["scope"] is None


@pytest.mark.parametrize(
    "body",
    [{"content": ""}, {"content": None}, {"status": "deleted"}, {"status": None}, {"kind": "stated"}, {"evidence": []}],
)
async def test_invalid_patch_422(api, mems, body):
    assert (await api.patch(f"/memories/{mems['inferred']}", json=body, headers=auth(USER_A))).status_code == 422


async def test_delete_removes_memory_and_evidence(api, mems, session_factory):
    res = await api.delete(f"/memories/{mems['stated']}", headers=auth(USER_A))
    assert res.status_code == 204 and res.content == b""
    assert [m["id"] for m in (await api.get("/memories", headers=auth(USER_A))).json()] == [mems["inferred"]]
    assert await _usable(session_factory) == []
    assert (await api.delete(f"/memories/{mems['stated']}", headers=auth(USER_A))).status_code == 404


async def test_isolation(api, mems, session_factory):
    assert (await api.get("/memories", headers=auth(USER_B))).json() == []
    for method, path, kw in (("patch", f"/memories/{mems['stated']}", {"json": {"status": "off"}}),
                             ("post", f"/memories/{mems['inferred']}/confirm", {}),
                             ("delete", f"/memories/{mems['stated']}", {})):
        res = await getattr(api, method)(path, headers=auth(USER_B), **kw)
        assert res.status_code == 404 and res.json() == {"detail": "기억을 찾을 수 없습니다."}
    assert await _usable(session_factory, USER_B) == []
    assert await _usable(session_factory) == [mems["stated"]]


async def test_requires_auth(api):
    assert (await api.get("/memories")).status_code == 401
    assert (await api.delete("/memories/1")).status_code == 401


def test_create_input_validation():
    import pydantic

    with pytest.raises(pydantic.ValidationError):
        MemoryCreate(kind="guess", content="x", source="user_message")
    with pytest.raises(pydantic.ValidationError):
        MemoryCreate(kind="stated", content="", source="user_message")
