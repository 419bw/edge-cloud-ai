"""云端 MQTT 消费者：监听边端告警 → 触发 Agent 分析 → 存数据库。

实现：
- paho-mqtt 订阅 edge/+/alert
- 收到告警后调 EdgeCloudAgent.analyze_alert()
- 把分析结果 + 原始告警写入 SQLite
- 同时 publish 回 dashboard（通过内部事件总线，或直接写 SQLite）
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Callable, Optional

from shared.topics import build_edge_alert_topic

logger = logging.getLogger(__name__)


class MqttAlertConsumer:
    """云端告警消费者。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 1883,
                 on_alert: Optional[Callable[[dict], str]] = None,
                 on_result: Optional[Callable[[dict, str], None]] = None):
        """
        参数：
            host: MQTT broker 地址
            port: MQTT broker 端口
            on_alert: 收到告警时的处理函数（返回分析结果字符串）
            on_result: 处理完毕后的回调（alert_dict, result_str）
        """
        self.host = host
        self.port = port
        self.on_alert = on_alert
        self.on_result = on_result
        self._client = None
        self._connected = False
        self._stopped = False

    def start(self, timeout: float = 5.0) -> bool:
        """启动消费者。"""
        try:
            import paho.mqtt.client as mqtt
            from paho.mqtt.client import CallbackAPIVersion
        except ImportError:
            logger.error("缺少 paho-mqtt")
            return False

        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=f"cloud-consumer-{time.time()}",
        )
        self._client.reconnect_delay_set(min_delay=1, max_delay=60)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

        try:
            self._client.connect_async(self.host, self.port, keepalive=60)
            self._client.loop_start()

            t0 = time.time()
            while time.time() - t0 < timeout:
                if self._connected:
                    break
                time.sleep(0.1)
            return self._connected
        except Exception as e:
            logger.error(f"[consumer] 连接失败: {e}")
            return False

    def stop(self):
        """停止消费者。"""
        self._stopped = True
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
            self._client = None

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            self._connected = True
            # 订阅所有边端的告警
            topic = "edge/+/alert"
            client.subscribe(topic, qos=1)
            logger.info(f"[consumer] ✓ 已连接 {self.host}:{self.port}, 订阅 {topic}")
        else:
            logger.warning(f"[consumer] 连接失败 reason={reason_code}")

    def _on_message(self, client, userdata, msg):
        """收到告警消息。"""
        if self._stopped:
            return
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            logger.info(f"[consumer] 收到告警: {payload.get('device_id')} {payload.get('reason')}")
        except Exception as e:
            logger.error(f"[consumer] 解析失败: {e}")
            return

        # 在后台线程处理（避免阻塞 MQTT loop）
        threading.Thread(
            target=self._handle_alert,
            args=(payload,),
            daemon=True,
        ).start()

    def _handle_alert(self, alert_dict: dict):
        """处理单条告警（后台线程）。"""
        if self.on_alert is None:
            logger.warning("[consumer] 未设置 on_alert 回调，跳过")
            return
        try:
            result = self.on_alert(alert_dict)
            if self.on_result is not None:
                self.on_result(alert_dict, result)
        except Exception as e:
            logger.error(f"[consumer] 处理告警失败: {e}")


# --------------------- 便捷函数 ---------------------

def start_consumer(agent, db_writer=None,
                   host: str = "127.0.0.1", port: int = 1883) -> MqttAlertConsumer:
    """启动带 Agent 的告警消费者。

    参数：
        agent: EdgeCloudAgent 实例
        db_writer: 接收 (alert, result) 的数据库写入函数
        host/port: MQTT 地址
    """
    consumer = MqttAlertConsumer(
        host=host, port=port,
        on_alert=agent.analyze_alert,
        on_result=db_writer,
    )
    consumer.start()
    return consumer
