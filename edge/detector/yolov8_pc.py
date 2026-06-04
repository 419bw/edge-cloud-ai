"""PC 后端：用 ultralytics 直接跑 yolov8n.pt。

适用场景：
- 开发/调试（在 PC 上快速验证）
- 无 Atlas 板时的 demo/答辩演示
- 流水线集成测试

性能参考（CPU only）：
- yolov8n 640x640: 5-8 FPS（i7/i9）
- yolov8n 320x320: 15-20 FPS

性能参考（GPU）：
- yolov8n 640x640: 50-100+ FPS
"""

from __future__ import annotations

from typing import List

import numpy as np

from shared.schemas import Detection as DetectionSchema
from .base import BaseDetector


class YoloV8PcBackend(BaseDetector):
    """PC 后端 YOLOv8 检测器（基于 ultralytics）。"""

    backend_name = "pc"

    def __init__(self, model_path: str, conf_threshold: float = 0.25,
                 iou_threshold: float = 0.45, img_size: int = 640,
                 device: str = ""):
        """
        参数：
            model_path: .pt 文件路径（如 yolov8n.pt）
            conf_threshold: 置信度阈值
            iou_threshold: NMS IoU 阈值
            img_size: 推理输入尺寸
            device: 推理设备，空=自动（GPU 优先），'cpu'/'0'/'cuda:0' 等
        """
        super().__init__(model_path, conf_threshold, iou_threshold, img_size)
        self.device = device or None  # None=ultralytics 自动选
        self.model = None
        self._class_names: dict[int, str] = {}

    def load(self) -> None:
        """加载 ultralytics YOLO 模型（首次会从网络下载权重）。"""
        from ultralytics import YOLO  # 延迟导入，避免 Atlas 上 ultralytics 装不上时整个模块崩溃

        self.model = YOLO(self.model_path)
        if self.device is not None:
            self.model.to(self.device)

        # 缓存类别名映射
        self._class_names = self.model.names  # dict[int, str]
        print(f"[pc] 已加载模型 {self.model_path}，设备={self.model.device}，"
              f"类别数={len(self._class_names)}")
        self._loaded = True

    def infer(self, frame: np.ndarray) -> List[DetectionSchema]:
        """单帧推理。

        ultralytics 返回 Results 对象，boxes 属性为 Boxes：
            boxes.xyxy  : (N, 4) 像素坐标
            boxes.conf  : (N,) 置信度
            boxes.cls   : (N,) 类别 id
        """
        if not self._loaded:
            self.load()

        # verbose=False 避免刷屏
        results = self.model.predict(
            frame,
            imgsz=self.img_size,
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            verbose=False,
        )

        detections: List[DetectionSchema] = []
        if not results:
            return detections

        result = results[0]
        if result.boxes is None or len(result.boxes) == 0:
            return detections

        xyxy = result.boxes.xyxy.cpu().numpy()      # (N, 4)
        confs = result.boxes.conf.cpu().numpy()     # (N,)
        cls_ids = result.boxes.cls.cpu().numpy().astype(int)  # (N,)

        for (x1, y1, x2, y2), conf, cls_id in zip(xyxy, confs, cls_ids):
            cls_name = self._class_names.get(int(cls_id), str(cls_id))
            detections.append(DetectionSchema(
                cls=cls_name,
                cls_id=int(cls_id),
                conf=float(conf),
                bbox=[float(x1), float(y1), float(x2), float(y2)],
            ))

        return detections
