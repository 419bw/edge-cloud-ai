"""视频流服务的测试。"""

import numpy as np


# --------------------- SharedFrame ---------------------

def test_shared_frame_init():
    """新创建的 SharedFrame 应为空状态。"""
    from edge.main import SharedFrame
    sf = SharedFrame()
    f, dets, fps = sf.get()
    assert f is None
    assert dets == []
    assert fps == 0.0


def test_shared_frame_update_and_get():
    from edge.main import SharedFrame

    sf = SharedFrame()
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    sf.update(frame, [], 10.5)

    f, dets, fps = sf.get()
    assert f is not None
    assert f.shape == (100, 200, 3)
    assert dets == []
    assert fps == 10.5


def test_shared_frame_concurrent_safety():
    """简单的并发安全测试。"""
    import threading
    from edge.main import SharedFrame

    sf = SharedFrame()

    def writer():
        for i in range(100):
            frame = np.full((10, 10, 3), i, dtype=np.uint8)
            sf.update(frame, [], float(i))

    def reader():
        for _ in range(100):
            sf.get()

    threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    f, _, _ = sf.get()
    assert f is not None


# --------------------- FastAPI 端点（重置 shared） ---------------------

def _reset():
    """每个测试前后重置 shared，避免状态污染。"""
    from edge.video_server.app import _set_shared
    _set_shared(None)


def test_health_endpoint_without_shared():
    """未初始化 shared 时 health 返回 503。"""
    from fastapi.testclient import TestClient
    from edge.video_server.app import app
    _reset()
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 503


def test_stats_endpoint_without_shared():
    """未初始化 shared 时 stats 返回 503。"""
    from fastapi.testclient import TestClient
    from edge.video_server.app import app
    _reset()
    client = TestClient(app)
    r = client.get("/stats")
    assert r.status_code == 503


def test_snapshot_endpoint_without_shared():
    """未初始化 shared 时 snapshot 返回 503。"""
    from fastapi.testclient import TestClient
    from edge.video_server.app import app
    _reset()
    client = TestClient(app)
    r = client.get("/snapshot")
    assert r.status_code == 503


# --------------------- FastAPI 端点（初始化 shared 后） ---------------------

def test_health_endpoint_with_shared():
    from fastapi.testclient import TestClient
    from edge.main import SharedFrame
    from edge.video_server.app import app, _set_shared
    _reset()

    sf = SharedFrame()
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    sf.update(frame, [], 10.0)
    _set_shared(sf, jpeg_quality=70)

    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert data["fps"] == 10.0


def test_stats_endpoint_with_detections():
    from fastapi.testclient import TestClient
    from edge.main import SharedFrame
    from shared import Detection
    from edge.video_server.app import app, _set_shared
    _reset()

    sf = SharedFrame()
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    dets = [
        Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 50, 50]),
        Detection(cls="person", cls_id=0, conf=0.8, bbox=[0, 0, 30, 30]),
        Detection(cls="car", cls_id=2, conf=0.7, bbox=[0, 0, 80, 80]),
    ]
    sf.update(frame, dets, 12.5)
    _set_shared(sf)

    client = TestClient(app)
    r = client.get("/stats")
    assert r.status_code == 200
    data = r.json()
    assert data["num_detections"] == 3
    assert data["class_counts"]["person"] == 2
    assert data["class_counts"]["car"] == 1
    assert data["fps"] == 12.5


def test_snapshot_endpoint_with_shared():
    """初始化 shared 后 snapshot 应返回 jpeg。"""
    from fastapi.testclient import TestClient
    from edge.main import SharedFrame
    from edge.video_server.app import app, _set_shared
    _reset()

    sf = SharedFrame()
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    sf.update(frame, [], 5.0)
    _set_shared(sf)

    client = TestClient(app)
    r = client.get("/snapshot")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert len(r.content) > 0

