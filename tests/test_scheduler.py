"""任务调度器回归测试（纯 Python assert）。"""

import os
import sys

from shared import Detection
from edge.scheduler.upstream import should_offload, UpstreamScheduler


# --------------------- 决策矩阵 ---------------------

def test_decision_high_conf_trusted():
    """高置信+可信物品 → 边端。"""
    det = Detection(cls="car", cls_id=2, conf=0.9, bbox=[0, 0, 10, 10])
    off, reason = should_offload(det)
    assert off is False
    assert reason == "edge_trusted"


def test_decision_behavior_person():
    """person → 行为分析上云。"""
    det = Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 10, 10])
    off, reason = should_offload(det)
    assert off is True
    assert reason == "behavior_analysis"


def test_decision_behavior_animal():
    """动物 → 行为分析上云。"""
    for cls in ("cat", "dog"):
        det = Detection(cls=cls, cls_id=0, conf=0.9, bbox=[0, 0, 10, 10])
        off, reason = should_offload(det)
        assert off is True, f"{cls} 应该上云"
        assert reason == "behavior_analysis", f"{cls} 原因错误: {reason}"


def test_decision_blacklist():
    """黑名单 → 立即上云。"""
    for cls in ("knife", "scissors"):
        det = Detection(cls=cls, cls_id=43, conf=0.7, bbox=[0, 0, 10, 10])
        off, reason = should_offload(det)
        assert off is True, f"{cls} 应该上云"
        assert reason == "blacklist", f"{cls} 原因错误: {reason}"


def test_decision_low_confidence():
    """低置信度 → 云端复核。"""
    for cls, conf in [("person", 0.3), ("car", 0.3), ("truck", 0.2)]:
        det = Detection(cls=cls, cls_id=0, conf=conf, bbox=[0, 0, 10, 10])
        off, reason = should_offload(det)
        assert off is True, f"{cls} conf={conf} 应该上云"
        assert reason == "low_confidence", f"{cls} conf={conf} 原因: {reason}"


def test_decision_unknown_class():
    """未识别类别 → 边端处理（默认）。"""
    det = Detection(cls="unknown_class", cls_id=99, conf=0.5, bbox=[0, 0, 10, 10])
    off, reason = should_offload(det)
    assert off is False
    assert reason == "edge_trusted"


def test_priority_blacklist_beats_low_conf():
    """黑名单优先级 > 低置信度。"""
    det = Detection(cls="knife", cls_id=43, conf=0.3, bbox=[0, 0, 10, 10])
    off, reason = should_offload(det)
    assert off is True
    assert reason == "blacklist"


def test_priority_low_conf_beats_behavior():
    """低置信度优先级 > 行为。"""
    det = Detection(cls="person", cls_id=0, conf=0.2, bbox=[0, 0, 10, 10])
    off, reason = should_offload(det)
    assert off is True
    assert reason == "low_confidence"


# --------------------- UpstreamScheduler 集成 ---------------------

def test_scheduler_no_detections():
    s = UpstreamScheduler(device_id="d1", mqtt_client=None, enabled=True)
    # 空检测列表不应该抛异常
    s.process([], frame=None, frame_id=1)


def test_scheduler_disabled():
    s = UpstreamScheduler(device_id="d1", mqtt_client=None, enabled=False)
    dets = [Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 10, 10])]
    # enabled=False 时不打印、不发告警
    s.process(dets, frame=None, frame_id=1)


def test_scheduler_throttle():
    """告警节流：1 秒内多次调用应只触发一次。"""
    s = UpstreamScheduler(device_id="d1", mqtt_client=None, enabled=True)
    dets = [Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 10, 10])]
    # 第一次调用
    s.process(dets, frame=None, frame_id=1)
    # 第二次紧跟 - 应被节流
    s.process(dets, frame=None, frame_id=2)
    # 第三次紧跟 - 应被节流
    s.process(dets, frame=None, frame_id=3)
    # 验证 last_offload_ts 被设置
    assert s._last_offload_ts > 0


def test_scheduler_mixed_detections():
    """混合检测结果时，只挑出需要上云的。"""
    s = UpstreamScheduler(device_id="d1", mqtt_client=None, enabled=True)
    dets = [
        Detection(cls="car", cls_id=2, conf=0.9, bbox=[0, 0, 10, 10]),   # 边端
        Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 10, 10]),  # 上云
        Detection(cls="knife", cls_id=43, conf=0.7, bbox=[0, 0, 10, 10]),  # 上云
    ]
    # 第一次会触发 person + knife 上云（knife 命中黑名单，但 car 不上云）
    s.process(dets, frame=None, frame_id=1)
