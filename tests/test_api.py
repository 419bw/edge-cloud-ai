"""云端 API 的回归测试。"""

import time
from pathlib import Path


def _reset_app_state():
    """重置全局状态。"""
    from cloud.api import server
    server.set_agent(None)
    server.set_db(None)
    server.set_consumer(None)


def test_health_no_services():
    """无 agent/db 时 health 仍返回 ok 但 agent_ready=False。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app

    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert data["agent_ready"] is False


def test_events_endpoint_no_db():
    """无 db 时 events 返回空。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app

    client = TestClient(app)
    r = client.get("/events")
    assert r.status_code == 200
    data = r.json()
    assert data["events"] == []


def test_stats_endpoint():
    """stats 端点。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app

    client = TestClient(app)
    r = client.get("/stats")
    assert r.status_code == 200


def test_chat_without_agent_returns_503():
    """无 agent 时 chat 返回 503。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app

    client = TestClient(app)
    r = client.post("/chat", json={"message": "hi"})
    assert r.status_code == 503


def test_alert_without_agent_returns_503():
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app

    client = TestClient(app)
    r = client.post("/alerts", json={
        "device_id": "d1", "ts": 0, "reason": "test", "detections": []
    })
    assert r.status_code == 503


# --------------------- 集成测试（用 mock agent） ---------------------

def test_chat_with_mock_agent(tmp_path):
    """注入 mock agent 后 chat 端点工作。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app, set_agent, set_db

    class MockAgent:
        def chat(self, user_text, history=None):
            return f"回复: {user_text}"

    set_agent(MockAgent())
    set_db(None)  # 不用 db

    client = TestClient(app)
    r = client.post("/chat", json={"message": "你好"})
    assert r.status_code == 200
    data = r.json()
    assert "你好" in data["reply"]

    # 清空聊天
    r2 = client.post("/chat/clear")
    assert r2.status_code == 200


def test_alert_with_mock_agent_inserts_event(tmp_path):
    """注入 mock agent + db 后，alert 端点会入库。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app, set_agent, set_db
    from cloud.db.events import EventDB

    class MockAgent:
        def analyze_alert(self, alert):
            return f"分析结果 for {alert.get('device_id')}"

    set_agent(MockAgent())
    db = EventDB(db_path=str(tmp_path / "test.db"))
    set_db(db)

    client = TestClient(app)
    r = client.post("/alerts", json={
        "device_id": "atlas-01",
        "ts": int(time.time() * 1000),
        "frame_id": 1,
        "reason": "behavior_analysis",
        "detections": [{"cls": "person", "cls_id": 0, "conf": 0.9, "bbox": [0, 0, 1, 1]}],
    })
    assert r.status_code == 200
    data = r.json()
    assert data["event_id"] > 0
    assert "atlas-01" in data["reply"]
    assert db.count_events() == 1


def test_events_query_with_real_db(tmp_path):
    """真实 db 下 events 端点能查到。"""
    _reset_app_state()
    from fastapi.testclient import TestClient
    from cloud.api.server import app, set_db
    from cloud.db.events import EventDB

    db = EventDB(db_path=str(tmp_path / "test.db"))
    for i in range(5):
        db.insert_event({
            "ts": int(time.time() * 1000),
            "device_id": f"d{i % 2}",
            "frame_id": i, "reason": "test",
            "detections": []
        })
    set_db(db)

    client = TestClient(app)
    r = client.get("/events?limit=10")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 5
    assert len(data["events"]) == 5

    r2 = client.get("/events?limit=2&device_id=d0")
    assert r2.status_code == 200
    data2 = r2.json()
    assert len(data2["events"]) == 2
    for e in data2["events"]:
        assert e["device_id"] == "d0"
