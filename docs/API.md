# API 文档

## 云端 REST API（端口 9000）

Base URL: `http://127.0.0.1:9000`

### GET /health

健康检查。

**响应**：
```json
{
  "ok": true,
  "agent_ready": true,
  "db_ready": true,
  "consumer_connected": false
}
```

### GET /events

获取最近事件（带分页与过滤）。

**Query 参数**：
- `limit` (int, 默认 50): 最多返回条数
- `device_id` (str, 可选): 按设备过滤

**响应**：
```json
{
  "events": [
    {
      "id": 1,
      "ts": 1717564800000,
      "device_id": "atlas-01",
      "frame_id": 42,
      "reason": "behavior_analysis",
      "detections_json": "[{\"cls\":\"person\",...}]",
      "crop_b64": "iVBORw0KGgo...",
      "thumb_b64": "iVBORw0KGgo...",
      "agent_reply": "## 分析报告\n...",
      "agent_status": "ok",
      "created_at": 1717564801
    }
  ],
  "total": 100
}
```

### GET /events/latest

获取最新一条事件。

### POST /chat

与 Agent 聊天。

**请求体**：
```json
{
  "message": "你好，介绍下你自己",
  "history": [
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."}
  ]
}
```

**响应**：
```json
{
  "reply": "我是商汤科技开发的...",
  "history": [...]
}
```

### POST /chat/clear

清空聊天历史。

### POST /alerts

HTTP 方式上报告警（边端兼容方案）。

**请求体**（AlertEvent schema）：
```json
{
  "device_id": "atlas-01",
  "ts": 1717564800000,
  "frame_id": 42,
  "reason": "blacklist",
  "detections": [
    {"cls": "knife", "cls_id": 43, "conf": 0.78, "bbox": [80, 80, 180, 180]}
  ],
  "crop_b64": "iVBORw0KGgo...",
  "thumb_b64": "iVBORw0KGgo..."
}
```

**响应**：
```json
{
  "event_id": 1,
  "reply": "## 分析报告\n..."
}
```

### GET /stats

系统统计。

**响应**：
```json
{
  "total_events": 100,
  "agent_ready": true,
  "consumer_connected": false
}
```

## 边端视频流（端口 8000）

Base URL: `http://127.0.0.1:8000`

### GET /video_feed

MJPEG 视频流。在 dashboard / 网页 / VLC 中可直接嵌入。

在 HTML 中：
```html
<img src="http://atlas-board:8000/video_feed" />
```

在 VLC 中：
```
打开网络串流 → http://atlas-board:8000/video_feed
```

### GET /snapshot

单帧 JPEG。

### GET /health

边端健康。

**响应**：
```json
{
  "ok": true,
  "fps": 17.3,
  "frame_available": true
}
```

### GET /stats

边端统计。

**响应**：
```json
{
  "fps": 17.3,
  "num_detections": 3,
  "class_counts": {"person": 2, "car": 1},
  "ts": 1717564800000
}
```

## MQTT 主题

### 边端发布

| 主题 | QoS | 用途 |
|------|-----|------|
| `edge/{device_id}/status` | 0 | 5s 一次心跳 |
| `edge/{device_id}/detection` | 0 | 每次检测都发 |
| `edge/{device_id}/alert` | 1 | 告警（必须到达） |

### 云端发布

| 主题 | QoS | 用途 |
|------|-----|------|
| `cloud/{device_id}/task` | 1 | 复杂任务下发 |
| `cloud/{device_id}/command` | 2 | 控制指令（恰好一次） |

## 数据模型 (Pydantic v2)

### Detection
```python
{
  "cls": "person",
  "cls_id": 0,
  "conf": 0.92,
  "bbox": [10.0, 20.0, 100.0, 200.0]  # 像素坐标
}
```

### AlertEvent
```python
{
  "device_id": "atlas-01",
  "ts": 1717564800000,  # 毫秒
  "frame_id": 42,
  "detections": [Detection, ...],
  "crop_b64": "iVBORw0KGgo...",  # 224x224 JPEG
  "thumb_b64": "iVBORw0KGgo...",  # 320x180 JPEG
  "reason": "blacklist"
}
```

### EdgeStatus
```python
{
  "device_id": "atlas-01",
  "ts": 1717564800000,
  "backend": "atlas",
  "fps": 18.3,
  "cpu_percent": 25.4,
  "mem_percent": 41.2,
  "npu_percent": 60.1,  # 仅 atlas 后端
  "uptime_s": 3600,
  "online": true
}
```
