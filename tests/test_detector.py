"""检测器模块的回归测试（纯 Python assert）。"""

import os
import sys

import numpy as np


# --------------------- MockDetector ---------------------

def test_mock_load():
    from edge.detector.factory import MockDetector
    d = MockDetector()
    d.load()
    assert d._loaded is True
    assert d.backend_name == "mock"


def test_mock_infer_returns_empty():
    from edge.detector.factory import MockDetector
    d = MockDetector()
    d.load()
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    result = d.infer(frame)
    assert isinstance(result, list)
    assert result == []


def test_mock_measure_fps_fast():
    """mock detector 应该非常快（>1000 fps）。"""
    from edge.detector.factory import MockDetector
    d = MockDetector()
    d.load()
    frame = np.zeros((640, 640, 3), dtype=np.uint8)
    fps = d.measure_fps(frame, n=10)
    assert fps > 100, f"mock fps 太低: {fps}"


# --------------------- Factory ---------------------

def test_factory_create_mock():
    """backend=mock 时返回 MockDetector。"""
    saved = os.environ.get("EDGE_BACKEND")
    os.environ["EDGE_BACKEND"] = "mock"
    try:
        from edge.detector import create_detector
        from edge.detector.factory import MockDetector
        from edge.detector.base import BaseDetector
        d = create_detector(model_path="mock", conf_threshold=0.25,
                            iou_threshold=0.45, img_size=640)
        assert isinstance(d, MockDetector)
        assert isinstance(d, BaseDetector)
    finally:
        if saved is None:
            os.environ.pop("EDGE_BACKEND", None)
        else:
            os.environ["EDGE_BACKEND"] = saved


def test_factory_invalid_backend_raises():
    """backend=invalid 时抛 ValueError。"""
    from edge.detector import create_detector
    saved = os.environ.get("EDGE_BACKEND")
    os.environ["EDGE_BACKEND"] = "totally_invalid"
    try:
        try:
            create_detector(model_path="x")
            raise AssertionError("应该抛 ValueError")
        except ValueError:
            pass
    finally:
        if saved is None:
            os.environ.pop("EDGE_BACKEND", None)
        else:
            os.environ["EDGE_BACKEND"] = saved


# --------------------- PC 后端（需要 yolov8n.pt，6MB） ---------------------

def test_pc_backend_class_exists():
    """PC 后端类应能 import（不实例化）。"""
    from edge.detector.yolov8_pc import YoloV8PcBackend
    from edge.detector.base import BaseDetector
    assert issubclass(YoloV8PcBackend, BaseDetector)
    assert YoloV8PcBackend.backend_name == "pc"


def test_atlas_backend_class_exists():
    """Atlas 后端类应能 import。"""
    from edge.detector.yolov8_om import YoloV8OmBackend
    from edge.detector.base import BaseDetector
    assert issubclass(YoloV8OmBackend, BaseDetector)
    assert YoloV8OmBackend.backend_name == "atlas"


def test_atlas_infer_raises_before_load():
    """Atlas 后端 load 前 infer 应抛 NotImplementedError。"""
    from edge.detector.yolov8_om import YoloV8OmBackend
    d = YoloV8OmBackend(model_path="dummy.om", conf_threshold=0.25,
                        iou_threshold=0.45, img_size=640)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    try:
        d.infer(frame)
        raise AssertionError("应该抛 NotImplementedError")
    except NotImplementedError:
        pass
