"""摄像头/视频源模块。

支持的数据源：
- USBCamera:  USB 摄像头（cv2.VideoCapture(0)）
- VideoFile:  本地视频文件回放（可循环，便于长时间 demo）
- RTSPCamera: 网络摄像头（cv2.VideoCapture(rtsp_url)）

通过 create_source(source) 自动选择。
"""

from .base import BaseSource
from .usbcam import USBCamera
from .videofile import VideoFile
from .factory import create_source

__all__ = ["BaseSource", "USBCamera", "VideoFile", "create_source"]
