"""向边端下发指令的工具。

当 Agent 分析完告警后，可以用这个工具向边端发指令：
- 切换模型
- 重新识别（re_identify）
- 暂停/恢复检测
- 更新告警阈值

实现：用 paho-mqtt 发布到 cloud/{device_id}/command
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from typing import Optional

from shared.schemas import CloudTask
from shared.topics import build_cloud_command_topic


# 全局 MQTT 客户端（懒加载）
_mqtt_client = None
_mqtt_lock = threading.Lock()
_mqtt_connected = False


def _ensure_mqtt():
    """确保 MQTT 客户端已连接。"""
    global _mqtt_client, _mqtt_connected

    if _mqtt_connected and _mqtt_client is not None:
        return _mqtt_client

    with _mqtt_lock:
        if _mqtt_connected and _mqtt_client is not None:
            return _mqtt_client

        try:
            import paho.mqtt.client as mqtt
            from paho.mqtt.client import CallbackAPIVersion
        except ImportError:
            print("[mqtt_publish] 缺少 paho-mqtt")
            return None

        host = os.environ.get("MQTT_HOST", "127.0.0.1")
        port = int(os.environ.get("MQTT_PORT", "1883"))
        client_id = f"cloud-publisher-{uuid.uuid4().hex[:8]}"

        _mqtt_client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=client_id,
        )
        _mqtt_client.reconnect_delay_set(min_delay=1, max_delay=60)

        def on_connect(client, userdata, flags, reason_code, properties=None):
            global _mqtt_connected
            _mqtt_connected = (reason_code == 0)

        _mqtt_client.on_connect = on_connect
        try:
            _mqtt_client.connect_async(host, port, keepalive=60)
            _mqtt_client.loop_start()
            import time
            time.sleep(0.5)  # 简单等待
        except Exception as e:
            print(f"[mqtt_publish] 连接失败: {e}")
            return None

        return _mqtt_client


def publish_command(device_id: str, kind: str, params: Optional[dict] = None) -> str:
    """向边端下发指令。

    参数：
        device_id: 目标设备 ID
        kind: 指令类型（re_identify / change_model / pause / resume）
        params: 额外参数

    返回：
        执行结果描述
    """
    client = _ensure_mqtt()
    if client is None:
        return f"[错误] MQTT 未连接，无法下发指令到 {device_id}"

    task = CloudTask(
        task_id=f"cmd-{uuid.uuid4().hex[:8]}",
        device_id=device_id,
        kind=kind,
        params=params or {},
    )

    topic = build_cloud_command_topic(device_id)
    payload = task.model_dump_json()
    try:
        info = client.publish(topic, payload, qos=2)  # QoS2 恰好一次
        info.wait_for_publish(timeout=3.0)
        if info.is_published():
            return f"✓ 指令已下发: {kind} -> {device_id} (task_id={task.task_id})"
        return f"[警告] 指令下发超时: {kind}"
    except Exception as e:
        return f"[错误] 下发失败: {type(e).__name__}: {e}"


# --------------------- Function calling schema ---------------------

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "publish_command",
        "description": "向边端设备下发控制指令（如切换模型、暂停检测、重新识别某个目标等）。",
        "parameters": {
            "type": "object",
            "properties": {
                "device_id": {
                    "type": "string",
                    "description": "目标边端设备 ID"
                },
                "kind": {
                    "type": "string",
                    "enum": ["re_identify", "change_model", "pause", "resume", "update_threshold"],
                    "description": "指令类型"
                },
                "params": {
                    "type": "object",
                    "description": "附加参数，例如 change_model 时传 {'model': 'yolov8s.om'}"
                }
            },
            "required": ["device_id", "kind"]
        }
    }
}
