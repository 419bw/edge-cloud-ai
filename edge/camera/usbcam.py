"""USB 摄像头数据源。

使用 OpenCV + V4L2 (Linux) / DirectShow (Windows) 抓帧。

注意：
- 在 Atlas 200I DK A2 上 USB 摄像头通常为 /dev/video0
- 桌面 PC 上根据设备插入顺序可能是 0/1/2
- 第一次调用 set() 可能需要 1-2 秒
"""

from __future__ import annotations

import time

import cv2
import numpy as np

from .base import BaseSource, FrameInfo


class USBCamera(BaseSource):
    """USB 摄像头数据源。"""

    def __init__(self, device_index: int = 0, width: int = 640, height: int = 480,
                 fps: int = 30, warmup_frames: int = 5):
        super().__init__(width, height)
        self.device_index = device_index
        self.fps = fps
        self.warmup_frames = warmup_frames
        self.cap: cv2.VideoCapture | None = None

    def open(self) -> bool:
        # 优先尝试 V4L2 (Linux/Atlas)，Windows 上 OpenCV 自动 fallback
        if hasattr(cv2, "CAP_V4L2"):
            self.cap = cv2.VideoCapture(self.device_index, cv2.CAP_V4L2)
        else:
            self.cap = cv2.VideoCapture(self.device_index)

        if not self.cap.isOpened():
            print(f"[usbcam] 无法打开设备 index={self.device_index}")
            return False

        # 设置分辨率和帧率
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)

        # 预热（UVC 摄像头前几帧通常是黑的）
        for _ in range(self.warmup_frames):
            self.cap.read()

        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        actual_fps = self.cap.get(cv2.CAP_PROP_FPS)
        print(f"[usbcam] 已打开设备 {self.device_index}: {actual_w}x{actual_h}@{actual_fps:.1f}fps")

        self._opened = True
        return True

    def read(self) -> FrameInfo | None:
        if self.cap is None or not self.cap.isOpened():
            return None

        ret, frame = self.cap.read()
        if not ret or frame is None:
            return None

        self._frame_id += 1
        return FrameInfo(
            frame=frame,
            frame_id=self._frame_id,
            ts_ms=int(time.time() * 1000),
        )

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()
        super().release()
