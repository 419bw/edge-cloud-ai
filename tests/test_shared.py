"""shared 模块的回归测试（纯 Python assert，无外部依赖）。"""

import json
import time

from shared import (
    AlertEvent,
    CloudTask,
    Detection,
    EdgeStatus,
    TaskDecision,
    TaskReason,
    build_edge_alert_topic,
    build_edge_status_topic,
    build_cloud_task_topic,
)


# --------------------- Detection ---------------------

def test_detection_basic():
    d = Detection(cls="person", cls_id=0, conf=0.85, bbox=[10, 20, 100, 200])
    assert d.cls == "person"
    assert d.conf == 0.85
    assert d.bbox == [10, 20, 100, 200]


def test_detection_conf_validation_too_high():
    try:
        Detection(cls="x", cls_id=0, conf=1.5, bbox=[0, 0, 1, 1])
        raise AssertionError("应该抛 ValueError")
    except ValueError:
        pass


def test_detection_conf_validation_too_low():
    try:
        Detection(cls="x", cls_id=0, conf=-0.1, bbox=[0, 0, 1, 1])
        raise AssertionError("应该抛 ValueError")
    except ValueError:
        pass


def test_detection_json_roundtrip():
    d = Detection(cls="car", cls_id=2, conf=0.7, bbox=[1, 2, 3, 4])
    j = d.model_dump_json()
    parsed = json.loads(j)
    assert parsed["cls"] == "car"
    assert parsed["conf"] == 0.7
    d2 = Detection.model_validate_json(j)
    assert d2.cls == d.cls
    assert d2.bbox == d.bbox


# --------------------- EdgeStatus ---------------------

def test_edge_status_default_ts():
    s = EdgeStatus(device_id="d1", backend="pc", fps=10.0)
    assert s.ts > 0
    # 毫秒级时间戳，应在 2022 年之后
    assert s.ts > 1_500_000_000_000


def test_edge_status_optional_npu():
    s_atlas = EdgeStatus(device_id="d1", backend="atlas", fps=20.0, npu_percent=50.0)
    assert s_atlas.npu_percent == 50.0
    s_pc = EdgeStatus(device_id="d1", backend="pc", fps=5.0)
    assert s_pc.npu_percent is None


# --------------------- AlertEvent ---------------------

def test_alert_event_minimal():
    e = AlertEvent(
        device_id="d1",
        detections=[Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 1, 1])],
        reason="behavior_analysis",
    )
    assert e.reason == "behavior_analysis"
    assert e.crop_b64 is None
    assert e.thumb_b64 is None


def test_alert_event_with_crops():
    e = AlertEvent(
        device_id="d1",
        detections=[Detection(cls="knife", cls_id=43, conf=0.8, bbox=[0, 0, 50, 50])],
        reason="blacklist",
        crop_b64="iVBORw0KGgo=",
    )
    j = e.model_dump_json()
    e2 = AlertEvent.model_validate_json(j)
    assert e2.crop_b64 == "iVBORw0KGgo="


# --------------------- Topics ---------------------

def test_topic_builders():
    assert build_edge_status_topic("atlas-01") == "edge/atlas-01/status"
    assert build_edge_alert_topic("atlas-01") == "edge/atlas-01/alert"
    assert build_cloud_task_topic("atlas-01") == "cloud/atlas-01/task"


def test_topic_with_spaces():
    topic = build_edge_status_topic("my device")
    assert topic == "edge/my device/status"


# --------------------- Enums ---------------------

def test_task_decision_values():
    assert TaskDecision.EDGE.value == "edge"
    assert TaskDecision.CLOUD.value == "cloud"


def test_task_reason_values():
    assert TaskReason.LOW_CONFIDENCE.value == "low_confidence"
    assert TaskReason.BLACKLIST.value == "blacklist"
    assert TaskReason.BEHAVIOR.value == "behavior_analysis"
    assert TaskReason.EDGE_TRUSTED.value == "edge_trusted"


# --------------------- CloudTask ---------------------

def test_cloud_task_creation():
    t = CloudTask(task_id="t1", device_id="d1", kind="re_identify")
    assert t.task_id == "t1"
    assert t.kind == "re_identify"
    assert t.params == {}
    assert t.ts > 0
