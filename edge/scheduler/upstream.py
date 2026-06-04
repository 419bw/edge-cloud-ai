"""上云任务调度器（完整版）。

决策规则（优先级从高到低）：
1. 黑名单（knife/scissors/fire）→ 立即上云
2. 低置信度（< 0.4）        → 云端复核
3. 高置信度 + 可信类别       → 边端自己处理
4. 行为类别 (person/cat/dog) → 云端分析
5. 其他                    → 边端处理

告警内容：
- 检测结果 JSON
- 目标裁剪图（base64 JPEG 224x224）
- 告警原因 + 时间戳 + 设备 ID
"""

from __future__ import annotations

import base64
import io
import logging
import time
from typing import List, Optional

import cv2
import numpy as np

from edge.config import (
    ALERT_CLASSES,
    BEHAVIOR_CLASSES,
    HIGH_CONF_THRESHOLD,
    LOW_CONF_THRESHOLD,
    TRUSTED_CLASSES,
)
from shared.schemas import AlertEvent, Detection, TaskReason

logger = logging.getLogger(__name__)


# 裁剪图配置
CROP_SIZE = 224           # 裁剪后 resize 到 224x224
CROP_JPEG_QUALITY = 70
THUMB_SIZE = (320, 180)   # 缩略图大小


# --------------------- 决策 ---------------------

def should_offload(detection: Detection) -> tuple[bool, str]:
    """判断单个检测目标是否需要上云。

    返回: (是否上云, 原因)
    """
    # 规则 1: 黑名单 → 立即上云
    if detection.cls in ALERT_CLASSES:
        return True, TaskReason.BLACKLIST.value

    # 规则 2: 低置信度 → 云端复核
    if detection.conf < LOW_CONF_THRESHOLD:
        return True, TaskReason.LOW_CONFIDENCE.value

    # 规则 3: 高置信度 + 可信类别 → 边端自己处理
    if detection.conf >= HIGH_CONF_THRESHOLD and detection.cls in TRUSTED_CLASSES:
        return False, TaskReason.EDGE_TRUSTED.value

    # 规则 4: 行为类别 → 云端分析
    if detection.cls in BEHAVIOR_CLASSES:
        return True, TaskReason.BEHAVIOR.value

    # 默认：边端处理
    return False, TaskReason.EDGE_TRUSTED.value


# --------------------- 图像裁剪 ---------------------

def crop_detection(frame: np.ndarray, det: Detection, size: int = CROP_SIZE) -> str:
    """根据 bbox 裁剪目标区域，resize 并编码为 base64 JPEG。

    参数：
        frame: 原始 BGR 图
        det: 单个检测结果
        size: 裁剪后 resize 的尺寸

    返回：
        base64 编码的 JPEG 字符串
    """
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = det.bbox

    # 截断到图像范围内
    x1 = max(0, min(int(x1), w - 1))
    y1 = max(0, min(int(y1), h - 1))
    x2 = max(0, min(int(x2), w))
    y2 = max(0, min(int(y2), h))

    if x2 <= x1 or y2 <= y1:
        # 退化情况：返回空
        return ""

    crop = frame[y1:y2, x1:x2]
    crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)

    ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), CROP_JPEG_QUALITY])
    if not ok:
        return ""
    return base64.b64encode(buf.tobytes()).decode("ascii")


def make_thumbnail(frame: np.ndarray, size: tuple[int, int] = THUMB_SIZE) -> str:
    """把整帧缩成小图，base64 编码（用于 dashboard 预览）。"""
    thumb = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", thumb, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
    if not ok:
        return ""
    return base64.b64encode(buf.tobytes()).decode("ascii")


# --------------------- 调度器主类 ---------------------

class UpstreamScheduler:
    """上云调度器（完整版）。"""

    def __init__(self, device_id: str, mqtt_client=None, enabled: bool = True,
                 min_interval_s: float = 1.0):
        """
        参数：
            device_id: 边端设备 ID
            mqtt_client: EdgeMqttClient 实例（可选）
            enabled: 是否启用调度
            min_interval_s: 两次告警之间的最小间隔（秒，防风暴）
        """
        self.device_id = device_id
        self.mqtt_client = mqtt_client
        self.enabled = enabled
        self.min_interval_s = min_interval_s
        self._last_offload_ts = 0.0
        self._low_conf_streak = 0

    def process(self, detections: List[Detection], frame: Optional[np.ndarray],
                frame_id: int):
        """处理一帧的检测结果，决定是否上云。"""
        if not self.enabled or not detections:
            return

        # 找需要上云的目标
        offload_targets: list[tuple[Detection, str]] = []
        for det in detections:
            need_offload, reason = should_offload(det)
            if need_offload:
                offload_targets.append((det, reason))

        if not offload_targets:
            return

        # 节流：每秒最多一次
        now = time.time()
        if now - self._last_offload_ts < self.min_interval_s:
            return
        self._last_offload_ts = now

        # 构造 AlertEvent（选第一个 offload target 作为主目标，附带其他检测）
        primary_det, primary_reason = offload_targets[0]
        crop_b64 = ""
        thumb_b64 = ""
        if frame is not None:
            try:
                crop_b64 = crop_detection(frame, primary_det)
                thumb_b64 = make_thumbnail(frame)
            except Exception as e:
                logger.warning(f"[scheduler] 图像裁剪失败: {e}")

        alert = AlertEvent(
            device_id=self.device_id,
            frame_id=frame_id,
            detections=detections,
            crop_b64=crop_b64 or None,
            thumb_b64=thumb_b64 or None,
            reason=primary_reason,
        )

        # 打印
        logger.info(
            f"[scheduler] frame={frame_id} 上云 {len(offload_targets)} 个目标 "
            f"(reason={primary_reason}): {[(d.cls, round(d.conf, 2)) for d, _ in offload_targets]}"
        )

        # 发 MQTT
        if self.mqtt_client is not None:
            try:
                ok = self.mqtt_client.publish_alert(alert)
                if not ok:
                    logger.warning("[scheduler] 告警发布失败")
            except Exception as e:
                logger.error(f"[scheduler] 告警发布异常: {e}")
