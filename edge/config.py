"""边端统一配置（环境变量驱动）。

支持的运行模式（通过 EDGE_BACKEND 环境变量切换）：
- EDGE_BACKEND=pc     → PC 模式，用 ultralytics 跑 yolov8n.pt
- EDGE_BACKEND=atlas  → Atlas 模式，用 pyacl 跑 yolov8n_*.om
- EDGE_BACKEND=mock   → 模拟模式，不跑真模型（用于纯开发调试）
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


# --------------------- 设备标识 ---------------------

def get_device_id() -> str:
    """自动生成稳定的设备 ID（hostname-based）。"""
    custom = os.environ.get("EDGE_DEVICE_ID")
    if custom:
        return custom
    return socket.gethostname().lower().replace(" ", "-")


# --------------------- 后端选择 ---------------------

def get_backend() -> str:
    """读取 EDGE_BACKEND 环境变量，默认 pc。"""
    return os.environ.get("EDGE_BACKEND", "pc").lower()


# --------------------- 模型路径 ---------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"


def get_model_path() -> str:
    """根据后端返回对应模型路径。"""
    backend = get_backend()
    if backend == "atlas":
        path = MODELS_DIR / "yolov8n_bs1_fp16.om"
        if not path.exists():
            raise FileNotFoundError(
                f"Atlas OM 模型不存在: {path}，请先跑 scripts/convert_yolov8_to_om.sh"
            )
        return str(path)
    elif backend == "pc":
        path = MODELS_DIR / "yolov8n.pt"
        if not path.exists():
            # 第一次跑 ultralytics 会自动下载，提示用户
            print(f"[config] 未发现 {path}，ultralytics 将自动下载 yolov8n.pt")
        return str(path)
    elif backend == "mock":
        return "mock"
    else:
        raise ValueError(f"未知 EDGE_BACKEND: {backend}，应为 pc / atlas / mock")


# --------------------- 摄像头配置 ---------------------

@dataclass
class CameraConfig:
    """摄像头/视频源配置。"""
    source: str = "auto"  # auto=自动检测，0=USB摄像头索引，rtsp://..., file path
    width: int = 640
    height: int = 480
    fps_target: int = 30
    loop_video: bool = True  # 视频文件循环播放
    fallback_video: str = str(PROJECT_ROOT / "scripts" / "demo_data" / "sample.mp4")


# --------------------- 推理配置 ---------------------

@dataclass
class DetectorConfig:
    """YOLO 推理配置。"""
    conf_threshold: float = 0.25      # YOLO 内置 NMS 前的置信度阈值
    iou_threshold: float = 0.45        # NMS IoU 阈值
    img_size: int = 640                # 推理输入尺寸
    classes: List[int] = field(default_factory=list)  # 过滤类别，空=全部


# --------------------- 调度器配置 ---------------------

# 可信类别（高置信度时边端自己处理"数量/存在性"等简单任务）
# 注意：person/cat/dog 不在这里，因为它们需要云端分析行为
TRUSTED_CLASSES = {"car", "truck", "bus", "bicycle", "motorcycle",
                   "chair", "laptop", "cell phone", "bottle",
                   "cup", "book", "tv", "mouse", "keyboard", "remote",
                   "umbrella", "backpack", "handbag", "suitcase",
                   "traffic light", "stop sign", "parking meter", "bench"}

# 黑名单类别（一旦出现立即上云）
ALERT_CLASSES = {"knife", "scissors", "fire"}  # YOLOv8 COCO 实际有 knife

# 行为分析类别（无论置信度都需要云端理解"在做什么"）
BEHAVIOR_CLASSES = {"person", "cat", "dog"}  # 人和动物的行为需要云端分析

# 任务判定阈值
LOW_CONF_THRESHOLD = 0.4
HIGH_CONF_THRESHOLD = 0.6


# --------------------- MQTT 配置 ---------------------

@dataclass
class MqttConfig:
    """MQTT 连接配置。"""
    host: str = ""           # 空 = 启动时从 MQTT_HOST 环境变量读
    port: int = 0            # 0 = 启动时从 MQTT_PORT 环境变量读
    username: str = ""
    password: str = ""
    keepalive: int = 60
    qos_detection: int = 0   # 检测结果用 QoS0（量大、可丢）
    qos_alert: int = 1       # 告警用 QoS1（必须到达）
    qos_command: int = 2     # 指令用 QoS2（恰好一次）

    def resolve_from_env(self):
        """从环境变量读 host/port（如未设则用本地默认）。"""
        import os
        if not self.host:
            self.host = os.environ.get("MQTT_HOST", "127.0.0.1")
        if not self.port:
            self.port = int(os.environ.get("MQTT_PORT", "1883"))
        return self


# --------------------- 视频流服务 ---------------------

@dataclass
class VideoServerConfig:
    """边端视频流服务配置。"""
    host: str = "0.0.0.0"
    port: int = 8000
    jpeg_quality: int = 70
