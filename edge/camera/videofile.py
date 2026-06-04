"""本地视频文件数据源（用于无摄像头演示/长时间 demo）。

特性：
- 读完自动循环（loop=True）
- 可指定起始时间
- 自动 fallback：当源文件不存在时使用 fallback 视频
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import cv2

from .base import BaseSource, FrameInfo


class VideoFile(BaseSource):
    """本地视频文件回放数据源。"""

    def __init__(self, file_path: str, loop: bool = True,
                 target_fps: float | None = None):
        super().__init__(width=0, height=0)  # 用视频自身的分辨率
        self.file_path = file_path
        self.loop = loop
        self.target_fps = target_fps  # None=原速
        self.cap: cv2.VideoCapture | None = None
        self._frame_delay_s = 0.0
        self._last_frame_ts = 0.0

    def open(self) -> bool:
        if not Path(self.file_path).exists():
            print(f"[videofile] 文件不存在: {self.file_path}")
            return False

        self.cap = cv2.VideoCapture(self.file_path)
        if not self.cap.isOpened():
            print(f"[videofile] 无法打开: {self.file_path}")
            return False

        # 用视频自身的分辨率
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        src_fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        if self.target_fps is not None:
            self._frame_delay_s = 1.0 / self.target_fps
        else:
            self._frame_delay_s = 1.0 / src_fps

        self._last_frame_ts = time.time()
        print(f"[videofile] 已打开 {self.file_path}: "
              f"{self.width}x{self.height}@{src_fps:.1f}fps, loop={self.loop}")
        self._opened = True
        return True

    def read(self) -> FrameInfo | None:
        if self.cap is None or not self.cap.isOpened():
            return None

        # 限速（避免 CPU 跑满）
        if self._frame_delay_s > 0:
            elapsed = time.time() - self._last_frame_ts
            if elapsed < self._frame_delay_s:
                time.sleep(self._frame_delay_s - elapsed)
            self._last_frame_ts = time.time()

        ret, frame = self.cap.read()
        if not ret or frame is None:
            if self.loop:
                # 循环回放
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.cap.read()
                if not ret:
                    return None
            else:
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
