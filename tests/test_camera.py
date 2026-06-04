"""摄像头数据源测试（纯 Python assert）。"""

import os
import sys
import tempfile
from pathlib import Path

import numpy as np


def _create_test_video(path: str, n_frames: int = 10, fps: int = 10,
                        w: int = 320, h: int = 240):
    """用 OpenCV 创建一个临时测试视频。"""
    import cv2
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(path, fourcc, fps, (w, h))
    for i in range(n_frames):
        # 写入不同颜色的帧方便观察
        color = (i * 25 % 255, 128, 64)
        frame = np.full((h, w, 3), color, dtype=np.uint8)
        writer.write(frame)
    writer.release()


# --------------------- VideoFile ---------------------

def test_video_nonexistent_file():
    from edge.camera.videofile import VideoFile
    v = VideoFile("/nonexistent/path.mp4", loop=True)
    assert v.open() is False


def test_video_create_and_play(tmp_path):
    from edge.camera.videofile import VideoFile

    video_path = str(tmp_path / "test.mp4")
    _create_test_video(video_path, n_frames=10, w=320, h=240)

    v = VideoFile(video_path, loop=True)
    assert v.open() is True
    assert v.width == 320
    assert v.height == 240

    info = v.read()
    assert info is not None
    assert info.frame.shape == (240, 320, 3)
    assert info.frame_id == 1

    info2 = v.read()
    assert info2.frame_id == 2

    v.release()


def test_video_loop(tmp_path):
    from edge.camera.videofile import VideoFile

    video_path = str(tmp_path / "short.mp4")
    _create_test_video(video_path, n_frames=3, fps=10, w=160, h=120)

    v = VideoFile(video_path, loop=True)
    v.open()
    # 读 5 帧（超过 3 帧，触发循环）
    for i in range(5):
        info = v.read()
        assert info is not None, f"第 {i} 帧应能读出"
    v.release()


# --------------------- USBCamera（不真测硬件，只测接口） ---------------------

def test_usbcam_init():
    from edge.camera.usbcam import USBCamera
    cam = USBCamera(device_index=0, width=640, height=480, fps=30)
    assert cam.device_index == 0
    assert cam.width == 640
    assert cam.height == 480
    assert cam.fps == 30
    assert cam.is_opened() is False


# --------------------- Factory ---------------------

def test_factory_nonexistent_source_raises():
    from edge.camera.factory import create_source
    try:
        create_source("/nonexistent/video.mp4", fallback_video=None)
        raise AssertionError("应该抛异常")
    except (RuntimeError, ValueError, FileNotFoundError):
        pass


def test_factory_video_mode_with_fallback(tmp_path):
    from edge.camera.factory import create_source

    video_path = str(tmp_path / "fallback.mp4")
    _create_test_video(video_path, n_frames=1, w=160, h=120)

    src = create_source("video", fallback_video=video_path)
    assert src.is_opened()
    info = src.read()
    assert info is not None
    src.release()
