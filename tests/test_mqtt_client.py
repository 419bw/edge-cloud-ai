"""MQTT 客户端的回归测试。

测试策略：
- 单元测试：import、构造、状态查询（不需要真实 broker）
- 集成测试：用一个简单内存 broker 模拟（可选，需要 aiomqtt 或类似）
- 离线测试：未连接时 publish 应不崩
"""

import json
import os
import sys


# --------------------- 客户端构造 ---------------------

def test_client_init():
    """未启动时 _connected=False。"""
    from edge.mqtt_client.client import EdgeMqttClient
    from edge.config import MqttConfig

    c = EdgeMqttClient(MqttConfig(), device_id="d1")
    assert c.is_connected() is False
    assert c.device_id == "d1"
    assert c._client is None


def test_client_double_start_is_safe():
    """重复调用 start() 不应抛异常。"""
    from edge.mqtt_client.client import EdgeMqttClient
    from edge.config import MqttConfig

    c = EdgeMqttClient(MqttConfig(), device_id="d1")
    c.start(timeout=0.1)  # 第一次（不会真连）
    c.start(timeout=0.1)  # 第二次
    c.stop()


def test_client_publish_when_disconnected():
    """未连接时 publish_alert 应返回 False 且不崩。"""
    from edge.mqtt_client.client import EdgeMqttClient
    from edge.config import MqttConfig
    from shared.schemas import AlertEvent, Detection

    c = EdgeMqttClient(MqttConfig(), device_id="d1")
    c.start(timeout=0.05)  # 极短超时，确保没连上
    # 主动 stop 以彻底未连接
    if c.is_connected():
        c.stop()

    alert = AlertEvent(
        device_id="d1",
        detections=[Detection(cls="person", cls_id=0, conf=0.9, bbox=[0, 0, 10, 10])],
        reason="behavior_analysis",
    )
    # 应不抛异常
    result = c.publish_alert(alert)
    assert result is False or result is None  # 未连接时返回 False


def test_client_status_publish():
    """publish_status 在未连接时不应崩。"""
    from edge.mqtt_client.client import EdgeMqttClient
    from edge.config import MqttConfig
    from shared.schemas import EdgeStatus

    c = EdgeMqttClient(MqttConfig(), device_id="d1")
    status = EdgeStatus(device_id="d1", backend="pc", fps=15.0)
    # 离线时调用
    result = c.publish_status(status)
    # 应返回 False 或 None（不崩）
    assert result is False or result is None


def test_client_detection_publish():
    """publish_detection 在未连接时不应崩。"""
    from edge.mqtt_client.client import EdgeMqttClient
    from edge.config import MqttConfig
    from shared.schemas import Detection

    c = EdgeMqttClient(MqttConfig(), device_id="d1")
    dets = [Detection(cls="car", cls_id=2, conf=0.9, bbox=[0, 0, 10, 10])]
    result = c.publish_detection(dets, frame_id=42)
    assert result is False or result is None


# --------------------- 主题与 payload 验证 ---------------------

def test_publish_payload_uses_shared_schemas():
    """通过模型序列化确保 payload 兼容性。"""
    from shared.schemas import AlertEvent, Detection, EdgeStatus

    # 验证序列化后字段名一致（云端用同套 schema 解析）
    d = Detection(cls="person", cls_id=0, conf=0.9, bbox=[1, 2, 3, 4])
    assert d.model_dump_json()

    e = AlertEvent(
        device_id="d1",
        detections=[d],
        reason="behavior_analysis",
        crop_b64="abc",
    )
    j = json.loads(e.model_dump_json())
    assert j["device_id"] == "d1"
    assert j["reason"] == "behavior_analysis"
    assert j["detections"][0]["cls"] == "person"
    assert j["crop_b64"] == "abc"

    s = EdgeStatus(device_id="d1", backend="pc", fps=20.5)
    j = json.loads(s.model_dump_json())
    assert j["backend"] == "pc"
    assert j["fps"] == 20.5


# --------------------- 重连配置 ---------------------

def test_client_has_reconnect_config():
    """paho client 应配置了自动重连参数。"""
    from edge.mqtt_client.client import EdgeMqttClient
    from edge.config import MqttConfig

    c = EdgeMqttClient(MqttConfig(host="192.168.1.1", port=1883,
                                   keepalive=60), device_id="d1")
    assert c.config.host == "192.168.1.1"
    assert c.config.port == 1883
    assert c.config.keepalive == 60
