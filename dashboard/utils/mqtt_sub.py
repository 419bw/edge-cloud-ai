"""Dashboard 订阅 MQTT 告警的工具（实时通知用）。"""

import json
import os
import threading
import time
from collections import deque
from typing import Optional


class AlertBuffer:
    """线程安全的告警环形缓冲（用于 dashboard 实时显示）。"""

    def __init__(self, max_size: int = 100):
        self._buf = deque(maxlen=max_size)
        self._lock = threading.Lock()

    def push(self, alert: dict):
        with self._lock:
            self._buf.append({
                **alert,
                "_received_at": time.time(),
            })

    def recent(self, n: int = 20) -> list[dict]:
        with self._lock:
            return list(self._buf)[-n:]

    def latest(self) -> Optional[dict]:
        with self._lock:
            return self._buf[-1] if self._buf else None


# 全局缓冲
_buffer: Optional[AlertBuffer] = None
_subscriber_thread: Optional[threading.Thread] = None
_stop_flag = threading.Event()


def start_subscriber(host: str = "127.0.0.1", port: int = 1883) -> AlertBuffer:
    """启动后台 MQTT 订阅线程。"""
    global _buffer, _subscriber_thread, _stop_flag

    if _buffer is not None and _subscriber_thread is not None and _subscriber_thread.is_alive():
        return _buffer

    _buffer = AlertBuffer()
    _stop_flag.clear()

    def _loop():
        try:
            import paho.mqtt.client as mqtt
            from paho.mqtt.client import CallbackAPIVersion
        except ImportError:
            print("[mqtt_sub] 缺少 paho-mqtt")
            return

        client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=f"dashboard-subscriber-{time.time()}",
        )
        client.reconnect_delay_set(min_delay=1, max_delay=30)

        def on_connect(client, userdata, flags, reason_code, properties=None):
            if reason_code == 0:
                client.subscribe("edge/+/alert", qos=0)
                print(f"[mqtt_sub] 已订阅 edge/+/alert @ {host}:{port}")

        def on_message(client, userdata, msg):
            try:
                payload = json.loads(msg.payload.decode("utf-8"))
                if _buffer is not None:
                    _buffer.push(payload)
            except Exception as e:
                print(f"[mqtt_sub] 解析失败: {e}")

        client.on_connect = on_connect
        client.on_message = on_message

        try:
            client.connect_async(host, port, keepalive=60)
            client.loop_start()
            while not _stop_flag.is_set():
                time.sleep(0.5)
            client.loop_stop()
            client.disconnect()
        except Exception as e:
            print(f"[mqtt_sub] 失败: {e}")

    _subscriber_thread = threading.Thread(target=_loop, daemon=True, name="mqtt-subscriber")
    _subscriber_thread.start()
    return _buffer


def stop_subscriber():
    global _stop_flag
    _stop_flag.set()


def get_buffer() -> Optional[AlertBuffer]:
    return _buffer
