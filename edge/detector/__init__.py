"""YOLO 检测器抽象与实现。

通过 EDGE_BACKEND 环境变量自动选择后端：
- pc      → YoloV8PcBackend（ultralytics）
- atlas   → YoloV8OmBackend（pyacl，板子到手后启用）
- mock    → MockBackend（仅返回空，不跑模型）

所有后端统一实现 BaseDetector.infer(frame) -> list[Detection]
其中 Detection 是 shared.schemas 中的标准模型。
"""

from .base import BaseDetector
from .factory import create_detector, MockDetector

# 重新导出 shared.schemas.Detection，方便调用方使用
from shared.schemas import Detection  # noqa: E402

__all__ = ["BaseDetector", "Detection", "create_detector", "MockDetector"]
