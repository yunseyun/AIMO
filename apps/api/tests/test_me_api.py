import pytest

from tests.conftest import USER_A, USER_B, auth

pytestmark = pytest.mark.anyio


async def test_me_returns_current_user(api):
    res = await api.get("/me", headers=auth(USER_A))
    assert res.status_code == 200
    assert res.json() == {"id": USER_A, "name": None}
    assert (await api.get("/me", headers=auth(USER_B))).json()["id"] == USER_B


async def test_me_requires_auth(api):
    assert (await api.get("/me")).status_code == 401
    assert (await api.get("/me", headers={"Authorization": "Bearer broken"})).status_code == 401
