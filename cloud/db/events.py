"""SQLite 事件数据库（云端持久化告警 + Agent 分析结果）。

表设计：
- events: 边端告警 + Agent 分析结果
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional


DEFAULT_DB_PATH = str(
    Path(__file__).resolve().parent.parent / "data" / "events.db"
)


class EventDB:
    """SQLite 事件库。"""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _init_schema(self):
        """创建表（如果不存在）。"""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            try:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts INTEGER NOT NULL,
                        device_id TEXT NOT NULL,
                        frame_id INTEGER,
                        reason TEXT NOT NULL,
                        detections_json TEXT NOT NULL,
                        crop_b64 TEXT,
                        thumb_b64 TEXT,
                        agent_reply TEXT,
                        agent_status TEXT,
                        created_at INTEGER DEFAULT (strftime('%s', 'now'))
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts DESC)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_events_device ON events(device_id, ts DESC)
                """)
                conn.commit()
            finally:
                conn.close()

    def insert_event(self, alert: dict, agent_reply: Optional[str] = None,
                     agent_status: str = "ok") -> int:
        """插入一条事件（告警 + Agent 回复）。"""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            try:
                cur = conn.execute(
                    """INSERT INTO events
                       (ts, device_id, frame_id, reason, detections_json,
                        crop_b64, thumb_b64, agent_reply, agent_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        alert.get("ts", int(time.time() * 1000)),
                        alert.get("device_id", "unknown"),
                        alert.get("frame_id", 0),
                        alert.get("reason", "unknown"),
                        json.dumps(alert.get("detections", []), ensure_ascii=False),
                        alert.get("crop_b64"),
                        alert.get("thumb_b64"),
                        agent_reply,
                        agent_status,
                    ),
                )
                conn.commit()
                return cur.lastrowid
            finally:
                conn.close()

    def get_recent_events(self, limit: int = 50, device_id: Optional[str] = None) -> list[dict]:
        """获取最近事件。"""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            try:
                if device_id:
                    rows = conn.execute(
                        "SELECT * FROM events WHERE device_id = ? ORDER BY ts DESC LIMIT ?",
                        (device_id, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM events ORDER BY ts DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def count_events(self) -> int:
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            try:
                cur = conn.execute("SELECT COUNT(*) FROM events")
                return cur.fetchone()[0]
            finally:
                conn.close()

    def clear(self):
        """清空表（测试用）。"""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            try:
                conn.execute("DELETE FROM events")
                conn.commit()
            finally:
                conn.close()
