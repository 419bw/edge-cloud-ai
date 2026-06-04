"""配置模块的回归测试。"""

import os
from edge.config import (
    ALERT_CLASSES,
    BEHAVIOR_CLASSES,
    HIGH_CONF_THRESHOLD,
    LOW_CONF_THRESHOLD,
    TRUSTED_CLASSES,
    get_backend,
    get_device_id,
)


# --------------------- Backend ---------------------

def test_default_backend_is_pc():
    """未设 EDGE_BACKEND 时默认为 pc。"""
    saved = os.environ.pop("EDGE_BACKEND", None)
    try:
        assert get_backend() == "pc"
    finally:
        if saved is not None:
            os.environ["EDGE_BACKEND"] = saved


def test_backend_from_env_lowercase():
    """小写 env 应原样返回。"""
    saved = os.environ.get("EDGE_BACKEND")
    os.environ["EDGE_BACKEND"] = "mock"
    try:
        assert get_backend() == "mock"
    finally:
        if saved is None:
            os.environ.pop("EDGE_BACKEND", None)
        else:
            os.environ["EDGE_BACKEND"] = saved


def test_backend_from_env_uppercase():
    """大写 env 应被 lower 化。"""
    saved = os.environ.get("EDGE_BACKEND")
    os.environ["EDGE_BACKEND"] = "ATLAS"
    try:
        assert get_backend() == "atlas"
    finally:
        if saved is None:
            os.environ.pop("EDGE_BACKEND", None)
        else:
            os.environ["EDGE_BACKEND"] = saved


def test_backend_invalid_raises():
    """无效后端应抛 ValueError。"""
    from edge.detector.factory import create_detector
    saved = os.environ.get("EDGE_BACKEND")
    os.environ["EDGE_BACKEND"] = "invalid_mode"
    try:
        try:
            create_detector(model_path="x", conf_threshold=0.25,
                            iou_threshold=0.45, img_size=640)
            raise AssertionError("应该抛 ValueError")
        except ValueError:
            pass
    finally:
        if saved is None:
            os.environ.pop("EDGE_BACKEND", None)
        else:
            os.environ["EDGE_BACKEND"] = saved


# --------------------- DeviceId ---------------------

def test_device_id_from_env():
    saved = os.environ.get("EDGE_DEVICE_ID")
    os.environ["EDGE_DEVICE_ID"] = "test-board-01"
    try:
        assert get_device_id() == "test-board-01"
    finally:
        if saved is None:
            os.environ.pop("EDGE_DEVICE_ID", None)
        else:
            os.environ["EDGE_DEVICE_ID"] = saved


def test_device_id_from_hostname():
    """未设 EDGE_DEVICE_ID 时用 hostname（替换空格）。"""
    saved = os.environ.get("EDGE_DEVICE_ID")
    os.environ.pop("EDGE_DEVICE_ID", None)
    try:
        d = get_device_id()
        assert d
        assert " " not in d
    finally:
        if saved is not None:
            os.environ["EDGE_DEVICE_ID"] = saved


# --------------------- Thresholds ---------------------

def test_thresholds_ordering():
    """低置信度阈值 < 高置信度阈值。"""
    assert LOW_CONF_THRESHOLD < HIGH_CONF_THRESHOLD


def test_thresholds_reasonable_range():
    """阈值应在合理范围内。"""
    assert 0.2 <= LOW_CONF_THRESHOLD <= 0.5
    assert 0.5 <= HIGH_CONF_THRESHOLD <= 0.9


# --------------------- Class Sets 一致性 ---------------------

def test_no_overlap_trusted_behavior():
    """TRUSTED 和 BEHAVIOR 不应重叠。"""
    overlap = TRUSTED_CLASSES & BEHAVIOR_CLASSES
    assert overlap == set(), f"重叠: {overlap}"


def test_no_overlap_trusted_alert():
    """TRUSTED 和 ALERT 不应重叠。"""
    overlap = TRUSTED_CLASSES & ALERT_CLASSES
    assert overlap == set(), f"重叠: {overlap}"


def test_no_overlap_behavior_alert():
    """BEHAVIOR 和 ALERT 不应重叠。"""
    overlap = BEHAVIOR_CLASSES & ALERT_CLASSES
    assert overlap == set(), f"重叠: {overlap}"


def test_all_sets_nonempty():
    assert len(TRUSTED_CLASSES) > 0
    assert len(ALERT_CLASSES) > 0
    assert len(BEHAVIOR_CLASSES) > 0


def test_alert_contains_knife():
    """YOLOv8 COCO 数据集有 knife 类，必须在黑名单中。"""
    assert "knife" in ALERT_CLASSES
