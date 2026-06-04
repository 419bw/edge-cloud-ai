"""视频源抽象基类。"""

from __future__ import annotations

import abc
from dataclasses import dataclass

import numpy as np


@dataclass
class FrameInfo:
    """一帧的元信息。"""
    frame: np.ndarray       # BGR 图
    frame_id: int           # 从 0 开始的递增编号
    ts_ms: int              # 抓帧时间戳（毫秒）


class BaseSource(abc.ABC):
    """视频源抽象基类。"""

    def __init__(self, width: int = 640, height: int = 480):
        self.width = width
        self.height = height
        self._frame_id = 0
        self._opened = False

    @abc.abstractmethod
    def open(self) -> bool:
        """打开视频源。返回是否成功。"""
        self._opened = True

    @abc.abstractmethod
    def read(self) -> FrameInfo | None:
        """读取一帧。读完/无信号时返回 None。"""
        ...

    def release(self) -> None:
        """释放资源。"""
        self._opened = False

    def is_opened(self) -> bool:
        return self._opened
