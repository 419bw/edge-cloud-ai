"""摄像头工厂：根据 source 字符串自动选择数据源。

支持的 source 写法：
- "auto"                → 自动检测：有摄像头用 USB，无则用 fallback 视频
- "0" / "1" / "2"      → USB 摄像头索引
- "rtsp://..."          → RTSP 网络流
- "/path/to/video.mp4"  → 本地视频文件
- "video"               → 强制使用 fallback 视频（demo 模式）
"""

from __future__ import annotations

import os
from pathlib import Path

from edge.config import get_device_id  # noqa: F401  保持引用以触发 config 初始化
from .base import BaseSource


def _try_open_usb() -> "USBCamera | None":
    from .usbcam import USBCamera
    cam = USBCamera(device_index=0)
    if cam.open():
        return cam
    cam.release()
    return None


def create_source(source: str, fallback_video: str | None = None,
                  **kwargs) -> BaseSource:
    """根据 source 字符串创建数据源实例。"""
    from .usbcam import USBCamera
    from .videofile import VideoFile

    # 强制视频模式
    if source == "video":
        if not fallback_video or not Path(fallback_video).exists():
            raise FileNotFoundError(
                f"video 模式需要 fallback 视频: {fallback_video}"
            )
        v = VideoFile(fallback_video, loop=True)
        if not v.open():
            raise RuntimeError(f"无法打开 fallback 视频: {fallback_video}")
        return v

    # RTSP
    if source.startswith("rtsp://") or source.startswith("http://") or source.startswith("https://"):
        from .videofile import VideoFile
        v = VideoFile(source, loop=False)
        if not v.open():
            raise RuntimeError(f"无法打开网络流: {source}")
        return v

    # 视频文件
    if Path(source).exists() and source.endswith((".mp4", ".avi", ".mov", ".mkv")):
        v = VideoFile(source, loop=True)
        if not v.open():
            raise RuntimeError(f"无法打开视频文件: {source}")
        return v

    # 数字 → USB 摄像头
    if source.isdigit():
        cam = USBCamera(device_index=int(source), **kwargs)
        if cam.open():
            return cam
        cam.release()
        # 失败了，看是否有 fallback
        if fallback_video and Path(fallback_video).exists():
            print(f"[camera] USB 摄像头 {source} 不可用，fallback 到 {fallback_video}")
            v = VideoFile(fallback_video, loop=True)
            v.open()
            return v
        raise RuntimeError(f"无法打开 USB 摄像头: {source}，且无 fallback 视频")

    # auto：先 USB 再 fallback
    if source == "auto":
        cam = _try_open_usb()
        if cam is not None:
            return cam
        if fallback_video and Path(fallback_video).exists():
            print(f"[camera] 未检测到 USB 摄像头，fallback 到 {fallback_video}")
            v = VideoFile(fallback_video, loop=True)
            v.open()
            return v
        raise RuntimeError(
            "auto 模式未找到任何视频源：请连接 USB 摄像头或指定 --video <path>"
        )

    raise ValueError(f"未知 source: {source}")
