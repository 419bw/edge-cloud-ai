"""边端 MQTT 客户端完整版。

特性：
- 自动重连（指数退避，paho-mqtt 内置）
- 离线消息缓存（paho 自带 queue_qos0_messages）
- QoS 分级：detection 用 QoS0（量大、可丢），alert 用 QoS1（必须到达）
- 订阅云端下发的指令（command 主题）
- 连接状态回调
- 多线程安全（paho 内部已加锁，外部 publish 也加锁）

主题约定：
- 发布：
  - edge/{device_id}/status      (QoS0, 5s 一次心跳)
  - edge/{device_id}/detection   (QoS0, 每次检测都发)
  - edge/{device_id}/alert       (QoS1, 告警必须到达)
- 订阅：
  - cloud/{device_id}/command    (QoS2, 控制指令恰好一次)
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Callable, Optional

import paho.mqtt.client as mqtt
from paho.mqtt.client import CallbackAPIVersion

from shared.schemas import AlertEvent, CloudTask, EdgeStatus
from shared.topics import (
    build_cloud_command_topic,
    build_edge_alert_topic,
    build_edge_detection_topic,
    build_edge_status_topic,
)

logger = logging.getLogger(__name__)


class EdgeMqttClient:
    """边端 MQTT 客户端。"""

    def __init__(self, mqtt_config, device_id: str,
                 on_command: Optional[Callable[[CloudTask], None]] = None):
        """
        参数：
            mqtt_config: edge.config.MqttConfig 实例
            device_id: 边端设备 ID
            on_command: 收到云端指令时的回调（可选）
        """
        self.config = mqtt_config
        self.device_id = device_id
        self.on_command = on_command

        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._lock = threading.Lock()
        self._stopped = False

    # --------------------- 生命周期 ---------------------

    def start(self, timeout: float = 5.0) -> bool:
        """启动客户端（非阻塞）。

        返回是否成功连接到 broker。
        """
        if self._client is not None:
            logger.warning("MQTT 客户端已启动，忽略重复调用")
            return self._connected

        # 使用 v2 callback API
        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=f"edge-{self.device_id}",
        )

        if self.config.username:
            self._client.username_pw_set(self.config.username, self.config.password)

        # 自动重连（指数退避，paho v2 永远重试）
        self._client.reconnect_delay_set(min_delay=1, max_delay=60)

        # 离线消息缓存
        self._client.max_queued_messages = 1000
        self._client.queue_qos0_messages = True

        # 回调
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        # 订阅云端指令
        cmd_topic = build_cloud_command_topic(self.device_id)
        self._client.subscribe(cmd_topic, qos=self.config.qos_command)
        logger.info(f"[mqtt] 订阅指令: {cmd_topic}")

        # 连接（非阻塞）
        try:
            self._client.connect_async(
                self.config.host,
                self.config.port,
                keepalive=self.config.keepalive,
            )
            self._client.loop_start()

            # 等待连接（最多 timeout 秒）
            import time
            t0 = time.time()
            while time.time() - t0 < timeout:
                if self._connected:
                    break
                time.sleep(0.1)
            if not self._connected:
                logger.warning(f"[mqtt] {timeout}s 内未连上 {self.config.host}:{self.config.port}")
            return self._connected
        except Exception as e:
            logger.error(f"[mqtt] 连接失败: {e}")
            return False

    def stop(self):
        """停止客户端。"""
        self._stopped = True
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception as e:
                logger.warning(f"[mqtt] 停止时出错: {e}")
            self._client = None
            self._connected = False
            logger.info(f"[mqtt] 已停止")

    def is_connected(self) -> bool:
        return self._connected

    # --------------------- 发布 ---------------------

    def publish_status(self, status: EdgeStatus) -> bool:
        """发布心跳状态（QoS0）。"""
        return self._publish(
            build_edge_status_topic(self.device_id),
            status.model_dump_json(),
            qos=0,
        )

    def publish_detection(self, detections: list, frame_id: int = 0) -> bool:
        """发布检测结果（QoS0）。

        参数：
            detections: List[Detection]
            frame_id: 帧编号
        """
        payload = {
            "device_id": self.device_id,
            "frame_id": frame_id,
            "ts": _now_ms(),
            "detections": [d.model_dump() for d in detections],
        }
        return self._publish(
            build_edge_detection_topic(self.device_id),
            json.dumps(payload, ensure_ascii=False),
            qos=self.config.qos_detection,
        )

    def publish_alert(self, alert: AlertEvent) -> bool:
        """发布告警（QoS1，必须到达）。"""
        return self._publish(
            build_edge_alert_topic(self.device_id),
            alert.model_dump_json(),
            qos=self.config.qos_alert,
        )

    def _publish(self, topic: str, payload: str, qos: int = 0) -> bool:
        """线程安全的发布。"""
        if not self._connected or self._client is None:
            logger.debug(f"[mqtt] 未连接，消息已加入离线队列: {topic}")
            # 离线时由 paho 的 queue_qos0_messages 缓存
            # 注意：QoS1/2 的消息如果未连接会被丢弃
        with self._lock:
            try:
                info = self._client.publish(topic, payload, qos=qos) if self._client else None
                if info is None:
                    return False
                # QoS0 立即返回，QoS1/2 等 ack
                if qos > 0:
                    info.wait_for_publish(timeout=2.0)
                return info.is_published()
            except Exception as e:
                logger.error(f"[mqtt] 发布失败 [{topic}]: {e}")
                return False

    # --------------------- 回调 ---------------------

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            self._connected = True
            logger.info(f"[mqtt] ✓ 已连接 broker {self.config.host}:{self.config.port}")
        else:
            self._connected = False
            logger.warning(f"[mqtt] 连接失败 reason={reason_code}")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        self._connected = False
        if not self._stopped:
            logger.warning(f"[mqtt] ✗ 断开连接 reason={reason_code}，将自动重连")

    def _on_message(self, client, userdata, msg):
        """收到云端指令。"""
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            task = CloudTask.model_validate(payload)
            logger.info(f"[mqtt] 收到云端指令: {task.task_id} {task.kind}")
            if self.on_command is not None:
                self.on_command(task)
        except Exception as e:
            logger.error(f"[mqtt] 解析指令失败: {e}, payload={msg.payload[:200]}")


# --------------------- 工具 ---------------------

def _now_ms() -> int:
    """当前时间毫秒时间戳。"""
    import time
    return int(time.time() * 1000)
