"""Atlas 后端：用 pyacl (acllite) 加载 OM 模型。

⚠️ 板子到手后才能跑通，此处只占位。

关键流程：
1. acl.init() 初始化 ACL
2. acl.rt.set_device(0) 指定 NPU 设备
3. acl.mdl.load_from_file("yolov8n_bs1_fp16.om") 加载模型
4. 申请输入/输出 device buffer
5. 图像预处理（letterbox 缩放到 640x640，归一化，CHW 布局）
6. memcpy host→device
7. acl.mdl.execute() 推理
8. memcpy device→host
9. 后处理：解码 (1, 84, 8400) 输出 + NMS

依赖：pip install acllite (Atlas 200I DK A2 官方包)
"""

from __future__ import annotations

from typing import List

import numpy as np

from shared.schemas import Detection as DetectionSchema
from .base import BaseDetector


class YoloV8OmBackend(BaseDetector):
    """Atlas 后端 YOLOv8 检测器（基于 pyacl/acllite）。"""

    backend_name = "atlas"

    def __init__(self, model_path: str, conf_threshold: float = 0.25,
                 iou_threshold: float = 0.45, img_size: int = 640,
                 device_id: int = 0):
        super().__init__(model_path, conf_threshold, iou_threshold, img_size)
        self.device_id = device_id
        self._model = None
        self._input_buf = None
        self._output_buf = None
        self._input_shape = None
        self._class_names: dict[int, str] = {}

    def load(self) -> None:
        """加载 OM 模型（板子上跑）。"""
        try:
            import acl  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "Atlas 后端需要 acllite/pyacl，但当前环境未安装。"
                "请确认 (1) 在 Atlas 板上运行 (2) CANN 已正确安装。"
            ) from e

        # ACL 初始化
        acl.init()
        acl.rt.set_device(self.device_id)

        # 加载模型
        self._model, _ = acl.mdl.load_from_file(self.model_path)
        self._model_desc = acl.mdl.create_desc(self._model)
        self._input_shape = acl.mdl.get_input_dims(self._model, 0)
        self._input_size = acl.mdl.get_input_size_by_index(self._model, 0)

        # 申请 device buffer
        self._input_buf, _ = acl.rt.malloc(self._input_size, 0)
        output_size = acl.mdl.get_output_size_by_index(self._model, 0)
        self._output_buf, _ = acl.rt.malloc(output_size, 0)

        print(f"[atlas] 已加载 OM 模型 {self.model_path}, "
              f"input_shape={self._input_shape}")
        self._loaded = True

    def infer(self, frame: np.ndarray) -> List[DetectionSchema]:
        """单帧推理（待板子到手后实现）。"""
        raise NotImplementedError(
            "Atlas 后端需要板子 + CANN 7.0.RC1 才能跑，"
            "请用 EDGE_BACKEND=pc 在 PC 上先验证全链路"
        )
