"""调度器图像处理（裁剪 + 缩略图）的测试。"""

import base64

import numpy as np


def _decode_b64(b64_str: str) -> bytes:
    """解码 base64 字符串为原始字节。"""
    return base64.b64decode(b64_str)


def test_crop_basic():
    """基本裁剪：返回一个非空 base64 字符串。"""
    from edge.scheduler.upstream import crop_detection
    from shared.schemas import Detection

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    det = Detection(cls="person", cls_id=0, conf=0.9, bbox=[100, 100, 300, 400])

    b64 = crop_detection(frame, det, size=224)
    assert b64, "应返回非空字符串"
    decoded = _decode_b64(b64)
    # JPEG 文件最小约 1KB（实际裁剪后可能更小），断言至少有 100 字节
    assert len(decoded) > 100, f"裁剪图太小: {len(decoded)} bytes"


def test_crop_out_of_bounds():
    """bbox 越界时应安全处理（截断到图像范围）。"""
    from edge.scheduler.upstream import crop_detection
    from shared.schemas import Detection

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    # bbox 超出图像
    det = Detection(cls="car", cls_id=2, conf=0.9, bbox=[-50, -50, 1000, 800])
    b64 = crop_detection(frame, det, size=224)
    assert b64, "越界裁剪应仍能处理"


def test_crop_zero_size():
    """bbox 退化为 0 大小时应返回空字符串。"""
    from edge.scheduler.upstream import crop_detection
    from shared.schemas import Detection

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    det = Detection(cls="x", cls_id=0, conf=0.5, bbox=[100, 100, 100, 100])
    b64 = crop_detection(frame, det, size=224)
    assert b64 == ""


def test_crop_custom_size():
    """自定义裁剪尺寸。"""
    from edge.scheduler.upstream import crop_detection
    from shared.schemas import Detection

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    det = Detection(cls="dog", cls_id=16, conf=0.85, bbox=[200, 150, 400, 350])

    b64_64 = crop_detection(frame, det, size=64)
    b64_224 = crop_detection(frame, det, size=224)
    assert b64_64 and b64_224
    # 64x64 的 JPEG 应比 224x224 的小
    assert len(_decode_b64(b64_64)) < len(_decode_b64(b64_224))


def test_thumbnail_basic():
    """缩略图生成。"""
    from edge.scheduler.upstream import make_thumbnail

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    b64 = make_thumbnail(frame, size=(320, 180))
    assert b64
    decoded = _decode_b64(b64)
    assert len(decoded) > 100


def test_thumbnail_custom_size():
    """自定义缩略图尺寸。"""
    from edge.scheduler.upstream import make_thumbnail

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    b64_small = make_thumbnail(frame, size=(160, 90))
    b64_large = make_thumbnail(frame, size=(640, 360))
    assert len(_decode_b64(b64_small)) < len(_decode_b64(b64_large))


# --------------------- 调度器集成（mock mqtt） ---------------------

def test_scheduler_publishes_alert_via_mqtt():
    """调度器应在判定上云时调用 mqtt_client.publish_alert。"""
    from edge.scheduler.upstream import UpstreamScheduler
    from shared.schemas import Detection, AlertEvent

    class MockMqtt:
        def __init__(self):
            self.published: list[AlertEvent] = []

        def publish_alert(self, alert: AlertEvent) -> bool:
            self.published.append(alert)
            return True

    mock_mqtt = MockMqtt()
    scheduler = UpstreamScheduler(
        device_id="d1",
        mqtt_client=mock_mqtt,
        enabled=True,
        min_interval_s=0,  # 不节流
    )

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    dets = [Detection(cls="person", cls_id=0, conf=0.9, bbox=[100, 100, 300, 400])]

    scheduler.process(dets, frame, frame_id=42)

    assert len(mock_mqtt.published) == 1
    alert = mock_mqtt.published[0]
    assert alert.device_id == "d1"
    assert alert.frame_id == 42
    assert alert.reason == "behavior_analysis"
    assert alert.crop_b64 is not None and alert.crop_b64
    assert alert.thumb_b64 is not None and alert.thumb_b64


def test_scheduler_no_publish_for_edge_trusted():
    """边端处理的检测结果不应发布告警。"""
    from edge.scheduler.upstream import UpstreamScheduler
    from shared.schemas import Detection, AlertEvent

    class MockMqtt:
        def __init__(self):
            self.published: list[AlertEvent] = []

        def publish_alert(self, alert: AlertEvent) -> bool:
            self.published.append(alert)
            return True

    mock_mqtt = MockMqtt()
    scheduler = UpstreamScheduler(
        device_id="d1", mqtt_client=mock_mqtt, enabled=True, min_interval_s=0
    )

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    dets = [Detection(cls="car", cls_id=2, conf=0.95, bbox=[100, 100, 300, 400])]
    scheduler.process(dets, frame, frame_id=1)

    # car 高置信+可信 → 边端处理，不上云
    assert len(mock_mqtt.published) == 0


def test_scheduler_throttle_prevents_flood():
    """节流：1 秒内多次应只发一次。"""
    import time
    from edge.scheduler.upstream import UpstreamScheduler
    from shared.schemas import Detection, AlertEvent

    class MockMqtt:
        def __init__(self):
            self.published: list[AlertEvent] = []

        def publish_alert(self, alert: AlertEvent) -> bool:
            self.published.append(alert)
            return True

    mock_mqtt = MockMqtt()
    scheduler = UpstreamScheduler(
        device_id="d1", mqtt_client=mock_mqtt, enabled=True, min_interval_s=2.0
    )

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    dets = [Detection(cls="person", cls_id=0, conf=0.9, bbox=[100, 100, 300, 400])]

    scheduler.process(dets, frame, frame_id=1)
    scheduler.process(dets, frame, frame_id=2)
    scheduler.process(dets, frame, frame_id=3)

    # 2 秒节流 → 3 次调用只发 1 次
    assert len(mock_mqtt.published) == 1


def test_scheduler_disabled_never_publishes():
    """enabled=False 时永不发告警。"""
    from edge.scheduler.upstream import UpstreamScheduler
    from shared.schemas import Detection, AlertEvent

    class MockMqtt:
        def __init__(self):
            self.published: list[AlertEvent] = []

        def publish_alert(self, alert: AlertEvent) -> bool:
            self.published.append(alert)
            return True

    mock_mqtt = MockMqtt()
    scheduler = UpstreamScheduler(
        device_id="d1", mqtt_client=mock_mqtt, enabled=False
    )

    frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    dets = [Detection(cls="knife", cls_id=43, conf=0.7, bbox=[100, 100, 200, 200])]
    scheduler.process(dets, frame, frame_id=1)

    assert len(mock_mqtt.published) == 0
