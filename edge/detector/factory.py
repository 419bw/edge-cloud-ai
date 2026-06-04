"""检测器工厂：根据 EDGE_BACKEND 环境变量自动创建对应后端。"""

from __future__ import annotations

from .base import BaseDetector
from . import yolov8_pc  # noqa: F401  确保 PC 后端被注册
from . import yolov8_om  # noqa: F401


def create_detector(model_path: str, conf_threshold: float = 0.25,
                    iou_threshold: float = 0.45, img_size: int = 640,
                    **kwargs) -> BaseDetector:
    """根据 EDGE_BACKEND 环境变量创建检测器实例。

    实际检测器类型：
    - EDGE_BACKEND=pc    → YoloV8PcBackend
    - EDGE_BACKEND=atlas → YoloV8OmBackend
    - EDGE_BACKEND=mock  → MockDetector
    """
    from edge.config import get_backend

    backend = get_backend()

    if backend == "pc":
        from .yolov8_pc import YoloV8PcBackend
        return YoloV8PcBackend(
            model_path=model_path,
            conf_threshold=conf_threshold,
            iou_threshold=iou_threshold,
            img_size=img_size,
            **kwargs,
        )
    elif backend == "atlas":
        from .yolov8_om import YoloV8OmBackend
        return YoloV8OmBackend(
            model_path=model_path,
            conf_threshold=conf_threshold,
            iou_threshold=iou_threshold,
            img_size=img_size,
            **kwargs,
        )
    elif backend == "mock":
        return MockDetector(
            conf_threshold=conf_threshold,
            iou_threshold=iou_threshold,
            img_size=img_size,
        )
    else:
        raise ValueError(f"未知 EDGE_BACKEND: {backend}")


class MockDetector(BaseDetector):
    """模拟检测器：不跑真模型，仅返回空结果。

    用于：
    - 纯流水线调试
    - 单元测试
    """

    backend_name = "mock"

    def __init__(self, conf_threshold: float = 0.25, iou_threshold: float = 0.45,
                 img_size: int = 640, **_unused):
        # 接受任意额外参数（保持与工厂函数 create_detector 的签名兼容）
        super().__init__(
            model_path="mock",  # mock 不需要模型路径
            conf_threshold=conf_threshold,
            iou_threshold=iou_threshold,
            img_size=img_size,
        )

    def load(self) -> None:
        self._loaded = True
        print("[mock] 模拟检测器已加载（不跑真模型）")

    def infer(self, frame):  # type: ignore[override]
        return []
