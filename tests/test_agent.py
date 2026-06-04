"""云端 Agent / 工具 / 事件库的回归测试。"""

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# --------------------- 事件库 ---------------------

def test_event_db_create_and_insert(tmp_path):
    """创建数据库、插入事件、读取。"""
    from cloud.db.events import EventDB
    db_path = str(tmp_path / "events.db")
    db = EventDB(db_path=db_path)

    alert = {
        "ts": int(time.time() * 1000),
        "device_id": "atlas-01",
        "frame_id": 42,
        "reason": "behavior_analysis",
        "detections": [
            {"cls": "person", "cls_id": 0, "conf": 0.9, "bbox": [1, 2, 3, 4]}
        ],
        "crop_b64": "fake",
        "thumb_b64": None,
    }
    eid = db.insert_event(alert, agent_reply="这是测试", agent_status="ok")
    assert eid > 0
    assert db.count_events() == 1

    events = db.get_recent_events(limit=10)
    assert len(events) == 1
    e = events[0]
    assert e["device_id"] == "atlas-01"
    assert e["reason"] == "behavior_analysis"
    assert e["agent_reply"] == "这是测试"
    assert e["agent_status"] == "ok"


def test_event_db_filter_by_device(tmp_path):
    """按 device_id 过滤。"""
    from cloud.db.events import EventDB
    db = EventDB(db_path=str(tmp_path / "events.db"))

    for dev in ["a", "b", "a", "a"]:
        db.insert_event({"ts": int(time.time()*1000), "device_id": dev,
                         "frame_id": 0, "reason": "test", "detections": []})

    assert db.count_events() == 4
    a_events = db.get_recent_events(device_id="a")
    assert len(a_events) == 3
    b_events = db.get_recent_events(device_id="b")
    assert len(b_events) == 1


def test_event_db_clear(tmp_path):
    """清空。"""
    from cloud.db.events import EventDB
    db = EventDB(db_path=str(tmp_path / "events.db"))
    db.insert_event({"ts": 0, "device_id": "x", "frame_id": 0, "reason": "x", "detections": []})
    assert db.count_events() == 1
    db.clear()
    assert db.count_events() == 0


# --------------------- 工具 schema ---------------------

def test_tavily_schema_format():
    """tavily 工具 schema 应是 OpenAI function calling 格式。"""
    from cloud.agent.tools import TAVILY_SCHEMA
    assert TAVILY_SCHEMA["type"] == "function"
    assert TAVILY_SCHEMA["function"]["name"] == "tavily_search"
    assert "query" in TAVILY_SCHEMA["function"]["parameters"]["properties"]


def test_rag_schema_format():
    from cloud.agent.tools import RAG_SCHEMA
    assert RAG_SCHEMA["function"]["name"] == "query_knowledge_base"


def test_mqtt_schema_format():
    from cloud.agent.tools import MQTT_SCHEMA
    assert MQTT_SCHEMA["function"]["name"] == "publish_command"
    assert "device_id" in MQTT_SCHEMA["function"]["parameters"]["required"]


def test_all_schemas_have_unique_names():
    """所有工具 schema 的 name 应唯一。"""
    from cloud.agent.tools import ALL_SCHEMAS
    names = [s["function"]["name"] for s in ALL_SCHEMAS]
    assert len(names) == len(set(names)), f"重名: {names}"


def test_execute_tool_unknown():
    """未知工具名应返回错误。"""
    from cloud.agent.tools import execute_tool
    r = execute_tool("nonexistent_tool", {})
    assert "错误" in r or "未知" in r


# --------------------- Agent 单元测试（不调真实 LLM） ---------------------

def test_agent_system_prompt_not_empty():
    """Agent 应有 system prompt。"""
    from cloud.agent.chain import SYSTEM_PROMPT
    assert len(SYSTEM_PROMPT) > 50


def test_agent_alert_message_construction():
    """AlertEvent 转 LLM 消息的格式。"""
    os.environ["SENSENOVA_API_KEY"] = "sk-test"
    from cloud.agent.chain import EdgeCloudAgent

    agent = EdgeCloudAgent()
    alert = {
        "device_id": "atlas-01",
        "ts": int(time.time() * 1000),
        "frame_id": 100,
        "reason": "behavior_analysis",
        "detections": [
            {"cls": "person", "cls_id": 0, "conf": 0.9, "bbox": [10, 20, 100, 200]}
        ],
        "crop_b64": "abc",
        "thumb_b64": "xyz",
    }
    messages = agent._build_alert_messages(alert)
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    content = messages[1]["content"]
    # 多模态：text + 2 张图
    text_items = [c for c in content if c["type"] == "text"]
    image_items = [c for c in content if c["type"] == "image_url"]
    assert len(text_items) >= 1
    assert len(image_items) == 2  # crop + thumb


def test_agent_alert_message_without_images():
    """无图像时也应能构造消息。"""
    os.environ["SENSENOVA_API_KEY"] = "sk-test"
    from cloud.agent.chain import EdgeCloudAgent

    agent = EdgeCloudAgent()
    alert = {
        "device_id": "d1", "ts": 0, "frame_id": 1, "reason": "low_confidence",
        "detections": [], "crop_b64": None, "thumb_b64": None,
    }
    messages = agent._build_alert_messages(alert)
    content = messages[1]["content"]
    image_items = [c for c in content if c["type"] == "image_url"]
    assert len(image_items) == 0  # 无图


# --------------------- Agent 真实 API 测试（可选） ---------------------

def _has_real_api_key():
    key = os.environ.get("SENSENOVA_API_KEY", "")
    return bool(key) and not key.startswith("sk-your-")


def test_agent_analyze_alert_real():
    """真实分析告警测试（需要 API Key）。"""
    if not _has_real_api_key():
        print("  [SKIP] 需真实 SENSENOVA_API_KEY")
        return
    os.environ["SENSENOVA_API_KEY"] = "sk-xw3OZ5LQuMyhalIY9dmIKUSeIz8u8tgc" if not os.environ.get("SENSENOVA_API_KEY") else os.environ["SENSENOVA_API_KEY"]
    from cloud.agent.chain import EdgeCloudAgent

    agent = EdgeCloudAgent()

    # 用 PIL 造一个 224x224 假图（蓝色块代表"目标"）
    try:
        from PIL import Image
        import io
        import base64
        img = Image.new("RGB", (224, 224), color=(100, 100, 200))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        crop_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    except ImportError:
        print("  [SKIP] 需 Pillow")
        return

    alert = {
        "device_id": "atlas-test",
        "ts": int(time.time() * 1000),
        "frame_id": 1,
        "reason": "behavior_analysis",
        "detections": [
            {"cls": "person", "cls_id": 0, "conf": 0.9, "bbox": [50, 50, 200, 200]}
        ],
        "crop_b64": crop_b64,
        "thumb_b64": crop_b64,
    }
    reply = agent.analyze_alert(alert)
    assert reply
    assert len(reply) > 20, f"回复太短: {reply}"
    print(f"\n[Agent 真实分析]\n{reply[:500]}")
