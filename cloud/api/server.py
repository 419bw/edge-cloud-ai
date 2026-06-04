"""云端 FastAPI 服务（dashboard 的 HTTP 接口）。

端点：
- GET  /health           健康检查
- GET  /events           事件列表（dashboard 日志用）
- GET  /events/latest    最新事件
- POST /chat             与 Agent 聊天
- POST /alerts           边端主动推送告警（兼容 HTTP）
- GET  /stats            系统统计
"""

from __future__ import annotations

import logging
import os
import threading
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Edge-Cloud AI Cloud API", version="0.1.0")

# 允许 dashboard 跨域调用
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局对象（启动时注入）
_agent = None
_db = None
_consumer = None
_chat_history: List[dict] = []  # 简单内存聊天记录


def set_agent(agent):
    global _agent
    _agent = agent


def set_db(db):
    global _db
    _db = db


def set_consumer(consumer):
    global _consumer
    _consumer = consumer


# --------------------- Schemas ---------------------

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[dict]] = None


class ChatResponse(BaseModel):
    reply: str
    history: List[dict]


class AlertPayload(BaseModel):
    device_id: str
    ts: int
    frame_id: int = 0
    reason: str
    detections: list
    crop_b64: Optional[str] = None
    thumb_b64: Optional[str] = None


# --------------------- Endpoints ---------------------

@app.get("/health")
def health():
    return {
        "ok": True,
        "agent_ready": _agent is not None,
        "db_ready": _db is not None,
        "consumer_connected": (_consumer._connected if _consumer else False),
    }


@app.get("/events")
def get_events(limit: int = 50, device_id: Optional[str] = None):
    if _db is None:
        return {"events": [], "total": 0, "warning": "db not initialized"}
    events = _db.get_recent_events(limit=limit, device_id=device_id)
    return {"events": events, "total": _db.count_events()}


@app.get("/events/latest")
def get_latest_event():
    if _db is None:
        raise HTTPException(503, "db not ready")
    events = _db.get_recent_events(limit=1)
    if not events:
        return None
    return events[0]


@app.post("/chat")
def chat(req: ChatRequest):
    """与 Agent 聊天。"""
    if _agent is None:
        raise HTTPException(503, "agent not initialized")

    history = req.history or _chat_history
    try:
        reply = _agent.chat(req.message, history=history)
    except Exception as e:
        raise HTTPException(500, f"agent error: {e}")

    # 更新历史
    new_history = list(history) + [
        {"role": "user", "content": req.message},
        {"role": "assistant", "content": reply},
    ]
    _chat_history.clear()
    _chat_history.extend(new_history[-20:])  # 保留最近 10 轮

    return ChatResponse(reply=reply, history=new_history)


@app.post("/chat/clear")
def clear_chat():
    _chat_history.clear()
    return {"ok": True}


@app.post("/alerts")
def post_alert(alert: AlertPayload):
    """HTTP 方式接收告警（兼容非 MQTT 场景）。"""
    if _agent is None or _db is None:
        raise HTTPException(503, "agent/db not ready")

    alert_dict = alert.model_dump()
    try:
        reply = _agent.analyze_alert(alert_dict)
        event_id = _db.insert_event(alert_dict, agent_reply=reply, agent_status="ok")
        return {"event_id": event_id, "reply": reply}
    except Exception as e:
        _db.insert_event(alert_dict, agent_reply=None, agent_status=f"error: {e}")
        raise HTTPException(500, f"process error: {e}")


@app.get("/stats")
def get_stats():
    """系统统计。"""
    if _db is None:
        return {"total_events": 0}
    return {
        "total_events": _db.count_events(),
        "agent_ready": _agent is not None,
        "consumer_connected": (_consumer._connected if _consumer else False),
    }


# --------------------- 启动入口 ---------------------

def start_server(host: str = "0.0.0.0", port: int = 9000):
    """启动 uvicorn（阻塞）。"""
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="warning")


def start_server_background(host: str = "0.0.0.0", port: int = 9000) -> threading.Thread:
    """后台线程启动 uvicorn。"""
    import uvicorn
    config = uvicorn.Config(app, host=host, port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name="cloud-api")
    thread.start()
    return thread
