"""데모 4장면 E2E: 목표 → 로드맵 → 실행 기록 → 재계획(승인 전/후)."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_demo_scenario():
    with TestClient(app) as c:
        assert c.get("/health").json() == {"status": "ok"}

        # 시드 (가용 8h, 작업 3개 = 300분)
        goal_id = c.post("/dev/seed").json()["goal_id"]
        roadmap = c.get(f"/goals/{goal_id}/roadmap").json()
        assert len(roadmap["milestones"]) == 4
        tasks = c.get("/tasks").json()
        assert len(tasks) == 3
        load = c.get("/load").json()
        assert load["remaining_minutes"] == 300 and load["feasible"] is True

        # 장면 3: "조사 절반 했어"
        research = next(t for t in tasks if "조사" in t["title"])
        r = c.post(f"/tasks/{research['id']}/progress", json={"status": "partial", "percent": 50}).json()
        assert r["task"]["status"] == "partial" and r["task"]["progress_percent"] == 50

        # 장면 4: 팀플로 가용 시간 8h -> 4h. 기능 구현을 미루자는 조정안
        impl = next(t for t in tasks if "구현" in t["title"])
        p = c.post(
            "/proposals",
            json={
                "reason": "이번 주 팀플로 가용 시간이 4시간으로 줄었어요",
                "new_available_minutes": 240,
                "changes": [{"task_id": impl["id"], "action": "postpone"}],
            },
        ).json()
        assert p["status"] == "pending"
        assert p["impact"]["after_availability_change"]["feasible"] is False  # 줄이기만 하면 초과
        assert p["impact"]["after_proposal"]["feasible"] is True

        # 승인 전: 계획은 그대로여야 한다 (미승인 변경 차단)
        impl_now = next(t for t in c.get("/tasks").json() if t["id"] == impl["id"])
        assert impl_now["status"] == "todo"
        assert c.get("/load").json()["available_minutes"] == 480

        # 승인 후: 실제 반영 + 이력
        assert c.post(f"/proposals/{p['id']}/approve").json()["status"] == "approved"
        impl_now = next(t for t in c.get("/tasks").json() if t["id"] == impl["id"])
        assert impl_now["status"] == "postponed"
        load = c.get("/load").json()
        assert load["available_minutes"] == 240 and load["feasible"] is True
        logs = c.get(f"/proposals/{p['id']}/logs").json()
        assert {l["field"] for l in logs} == {"status", "available_minutes"}

        # 이중 승인 차단
        assert c.post(f"/proposals/{p['id']}/approve").status_code == 409


def test_invalid_inputs():
    with TestClient(app) as c:
        c.post("/dev/seed")
        assert c.get("/goals/999").status_code == 404
        assert c.post("/tasks/999/progress", json={"status": "done"}).status_code == 404
        assert c.post("/tasks/1/progress", json={"status": "nope"}).status_code == 422
        bad = c.post("/proposals", json={"reason": "x", "changes": [{"task_id": 999, "action": "postpone"}]})
        assert bad.status_code == 404
