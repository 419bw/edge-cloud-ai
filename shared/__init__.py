"""共享模块：跨边-云-管理平台的常量、协议、模型定义。"""

from .topics import (
    TOPIC_EDGE_STATUS,
    TOPIC_EDGE_DETECTION,
    TOPIC_EDGE_ALERT,
    TOPIC_CLOUD_TASK,
    TOPIC_CLOUD_COMMAND,
    build_edge_status_topic,
    build_edge_detection_topic,
    build_edge_alert_topic,
    build_cloud_task_topic,
    build_cloud_command_topic,
)
from .schemas import (
    Detection,
    EdgeStatus,
    AlertEvent,
    CloudTask,
    TaskDecision,
    TaskReason,
)

__all__ = [
    "TOPIC_EDGE_STATUS",
    "TOPIC_EDGE_DETECTION",
    "TOPIC_EDGE_ALERT",
    "TOPIC_CLOUD_TASK",
    "TOPIC_CLOUD_COMMAND",
    "build_edge_status_topic",
    "build_edge_detection_topic",
    "build_edge_alert_topic",
    "build_cloud_task_topic",
    "build_cloud_command_topic",
    "Detection",
    "EdgeStatus",
    "AlertEvent",
    "CloudTask",
    "TaskDecision",
    "TaskReason",
]
