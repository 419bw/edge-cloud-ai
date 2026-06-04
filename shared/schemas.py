"""跨边-云-管理平台的数据模型（Pydantic v2）。

设计要点：
- 所有时间戳使用毫秒级 Unix 时间戳（int），跨语言兼容
- 图像字段统一使用 base64 编码的 JPEG 字符串
- 任务判定（TaskDecision）显式区分"边缘处理"/"上云"原因，便于 dashboard 分类展示
"""

from __future__ import annotations

import time
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


# --------------------- 边端→云端 ---------------------

class Detection(BaseModel):
    """单个检测目标（边端 YOLO 输出）"""
    cls: str = Field(..., description="类别名，如 person / car")
    cls_id: int = Field(..., description="YOLO 类别索引")
    conf: float = Field(..., ge=0.0, le=1.0, description="置信度")
    bbox: List[float] = Field(..., description="[x1, y1, x2, y2]，归一化坐标 0-1")


class EdgeStatus(BaseModel):
    """边端心跳/状态上报（每 5s 一次）"""
    device_id: str
    ts: int = Field(default_factory=lambda: int(time.time() * 1000))
    backend: str = Field(..., description="pc / atlas")
    fps: float
    cpu_percent: float = 0.0
    mem_percent: float = 0.0
    npu_percent: Optional[float] = Field(None, description="Atlas 后端才有")
    uptime_s: int = 0
    online: bool = True


class AlertEvent(BaseModel):
    """上云告警事件（带目标裁剪 base64 图）"""
    device_id: str
    ts: int = Field(default_factory=lambda: int(time.time() * 1000))
    frame_id: int = 0
    detections: List[Detection]
    # 关键目标裁剪图（base64 JPEG 224x224），不上传整帧节省带宽
    crop_b64: Optional[str] = None
    # 任务判定原因
    reason: str = Field(..., description="low_confidence / blacklist / behavior_analysis / manual")
    # 原始帧缩略图（base64 JPEG 320x180 可选）
    thumb_b64: Optional[str] = None


# --------------------- 云端→边端 ---------------------

class TaskDecision(str, Enum):
    """任务判定结果"""
    EDGE = "edge"          # 边端处理
    CLOUD = "cloud"        # 上云处理


class TaskReason(str, Enum):
    """上云原因"""
    LOW_CONFIDENCE = "low_confidence"      # 置信度低
    BLACKLIST = "blacklist"                 # 黑名单类别
    BEHAVIOR = "behavior_analysis"          # 行为分析需求
    MANUAL = "manual"                        # 用户手动 challenge
    EDGE_TRUSTED = "edge_trusted"            # 边端可信，不上云


class CloudTask(BaseModel):
    """云端下发的复杂任务指令"""
    task_id: str
    device_id: str
    ts: int = Field(default_factory=lambda: int(time.time() * 1000))
    kind: str = Field(..., description="re_identify / change_model / challenge")
    params: dict = Field(default_factory=dict)
