"""检测器抽象基类。

任何后端（PC / Atlas / Mock）都需实现：
- load(): 加载模型
- infer(frame) -> List[Detection]: 单帧推理
- warmup(): 预热（Atlas NPU 第一次推理会编译算子，必须预热）
- backend_name: 字符串标识，写入 EdgeStatus
"""

from __future__ import annotations

import abc
import time
from typing import List

import numpy as np

from shared.schemas import Detection as DetectionSchema


class BaseDetector(abc.ABC):
    """YOLO 检测器抽象基类。"""

    backend_name: str = "base"

    def __init__(self, model_path: str, conf_threshold: float = 0.25,
                 iou_threshold: float = 0.45, img_size: int = 640):
        self.model_path = model_path
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.img_size = img_size
        self._loaded = False

    @abc.abstractmethod
    def load(self) -> None:
        """加载模型。"""
        self._loaded = True

    @abc.abstractmethod
    def infer(self, frame: np.ndarray) -> List[DetectionSchema]:
        """对单帧进行推理。

        参数：
            frame: BGR 格式 numpy 数组，shape=(H, W, 3)

        返回：
            Detection 列表，bbox 字段使用**像素坐标** [x1, y1, x2, y2]
        """
        raise NotImplementedError

    def warmup(self, n: int = 2) -> None:
        """预热推理（NPU 第一次执行会编译算子，预热避免首帧延迟）。"""
        if not self._loaded:
            self.load()
        dummy = np.zeros((self.img_size, self.img_size, 3), dtype=np.uint8)
        for _ in range(n):
            self.infer(dummy)
        print(f"[{self.backend_name}] 预热完成")

    def measure_fps(self, frame: np.ndarray, n: int = 30) -> float:
        """测量推理 FPS（不含前后处理）。"""
        for _ in range(3):  # 3 次预热
            self.infer(frame)
        t0 = time.time()
        for _ in range(n):
            self.infer(frame)
        elapsed = time.time() - t0
        return n / max(elapsed, 1e-6)  # 防止零除（mock 后端太快）
