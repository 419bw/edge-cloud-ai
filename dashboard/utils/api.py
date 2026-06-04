"""Dashboard 调云端 API 的工具函数。"""

import os
from typing import Any, Optional

import requests


def _get_api_url() -> str:
    return os.environ.get("CLOUD_API_URL", "http://127.0.0.1:9000")


def get_health() -> dict:
    """获取云端健康状态。"""
    try:
        r = requests.get(f"{_get_api_url()}/health", timeout=2.0)
        return r.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_stats() -> dict:
    """获取统计。"""
    try:
        r = requests.get(f"{_get_api_url()}/stats", timeout=2.0)
        return r.json()
    except Exception as e:
        return {"total_events": 0, "error": str(e)}


def get_events(limit: int = 50, device_id: Optional[str] = None) -> dict:
    """获取最近事件。"""
    try:
        params = {"limit": limit}
        if device_id:
            params["device_id"] = device_id
        r = requests.get(f"{_get_api_url()}/events", params=params, timeout=2.0)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"events": [], "total": 0, "error": str(e)}


def get_latest_event() -> Optional[dict]:
    """获取最新一条事件。"""
    try:
        r = requests.get(f"{_get_api_url()}/events/latest", timeout=2.0)
        if r.status_code == 200 and r.content:
            return r.json()
    except Exception:
        pass
    return None


def chat(message: str, history: Optional[list] = None) -> dict:
    """调 Agent 聊天。"""
    try:
        r = requests.post(
            f"{_get_api_url()}/chat",
            json={"message": message, "history": history or []},
            timeout=60.0,
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"reply": f"[错误] {type(e).__name__}: {e}", "history": []}


def clear_chat() -> bool:
    """清空聊天历史。"""
    try:
        r = requests.post(f"{_get_api_url()}/chat/clear", timeout=2.0)
        return r.status_code == 200
    except Exception:
        return False


def upload_alert(alert: dict) -> dict:
    """HTTP 方式上报告警。"""
    try:
        r = requests.post(
            f"{_get_api_url()}/alerts",
            json=alert,
            timeout=60.0,
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e)}
