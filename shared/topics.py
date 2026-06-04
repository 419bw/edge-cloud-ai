"""MQTT 主题常量与构建函数。

主题设计原则：
- 边端发布：edge/{device_id}/{kind}
- 云端发布：cloud/{device_id}/{kind}
- 共享订阅：$share/edge/+/detection 用于多 worker 负载均衡
- 设备无关的指令用 $share/cloud/+/command
"""

# 边端发布主题
TOPIC_EDGE_STATUS = "edge/{device_id}/status"
TOPIC_EDGE_DETECTION = "edge/{device_id}/detection"
TOPIC_EDGE_ALERT = "edge/{device_id}/alert"

# 云端发布主题
TOPIC_CLOUD_TASK = "cloud/{device_id}/task"
TOPIC_CLOUD_COMMAND = "cloud/{device_id}/command"


def build_edge_status_topic(device_id: str) -> str:
    return TOPIC_EDGE_STATUS.format(device_id=device_id)


def build_edge_detection_topic(device_id: str) -> str:
    return TOPIC_EDGE_DETECTION.format(device_id=device_id)


def build_edge_alert_topic(device_id: str) -> str:
    return TOPIC_EDGE_ALERT.format(device_id=device_id)


def build_cloud_task_topic(device_id: str) -> str:
    return TOPIC_CLOUD_TASK.format(device_id=device_id)


def build_cloud_command_topic(device_id: str) -> str:
    return TOPIC_CLOUD_COMMAND.format(device_id=device_id)
