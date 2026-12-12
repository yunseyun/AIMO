from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_unknown_route_404():
    res = client.get("/does-not-exist")
    assert res.status_code == 404
    assert "detail" in res.json()


def test_cors_preflight_allows_origin():
    res = client.options(
        "/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert res.status_code == 200
    assert "access-control-allow-origin" in res.headers

