"""边端 FastAPI MJPEG 视频流服务。

Dashboard 通过 http://edge-host:8000/video_feed 拉流。

实现要点：
- 启动一个后台线程运行 uvicorn（避免阻塞主推理循环）
- /video_feed 返回 multipart/x-mixed-replace JPEG 流
- /snapshot 返回单帧 JPEG（用于拍照/快照）
- /health 返回健康状态
- /stats 返回当前 FPS、检测数、类别计数
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

import cv2
import numpy as np
from fastapi import FastAPI, Response
from fastapi.responses import StreamingResponse, JSONResponse

if TYPE_CHECKING:
    from edge.main import SharedFrame


app = FastAPI(title="Edge Video Server", version="0.1.0")
_shared: "SharedFrame | None" = None
_jpeg_quality: int = 70


def _set_shared(shared: "SharedFrame | None" = None, jpeg_quality: int = 70):
    """注入共享帧（测试用：传 None 重置为初始状态）。"""
    global _shared, _jpeg_quality
    _shared = shared
    _jpeg_quality = jpeg_quality


def _reset_shared():
    """重置 shared 状态（测试隔离用）。"""
    _set_shared(None)


def _encode_jpeg(frame: np.ndarray) -> bytes:
    encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), _jpeg_quality]
    ok, buf = cv2.imencode(".jpg", frame, encode_params)
    if not ok:
        return b""
    return buf.tobytes()


def _mjpeg_generator():
    """MJPEG 流生成器。"""
    last_frame_id = -1
    while True:
        if _shared is None:
            time.sleep(0.1)
            continue
        frame, _, fps = _shared.get()
        if frame is None:
            time.sleep(0.05)
            continue
        # 避免重复发同一帧
        # frame_id 通过 SharedFrame 检测，但当前实现没有暴露，我们用 timestamp
        jpeg = _encode_jpeg(frame)
        if not jpeg:
            time.sleep(0.05)
            continue
        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n")
        time.sleep(1 / 30)  # 限速 30fps


@app.get("/video_feed")
def video_feed():
    """MJPEG 视频流。"""
    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/snapshot")
def snapshot() -> Response:
    """返回当前帧的 JPEG（用于拍照/快照）。"""
    if _shared is None:
        return Response(content=b"", status_code=503)
    frame, _, _ = _shared.get()
    if frame is None:
        return Response(content=b"", status_code=503)
    return Response(content=_encode_jpeg(frame), media_type="image/jpeg")


@app.get("/health")
def health():
    """健康检查。"""
    if _shared is None:
        return JSONResponse({"ok": False, "reason": "shared not initialized"}, status_code=503)
    frame, _, fps = _shared.get()
    return JSONResponse({
        "ok": frame is not None,
        "fps": round(fps, 2),
        "frame_available": frame is not None,
    })


@app.get("/stats")
def stats():
    """当前统计。"""
    if _shared is None:
        return JSONResponse({"error": "shared not initialized"}, status_code=503)
    frame, detections, fps = _shared.get()
    cls_count: dict[str, int] = {}
    for det in detections:
        cls_count[det.cls] = cls_count.get(det.cls, 0) + 1
    return JSONResponse({
        "fps": round(fps, 2),
        "num_detections": len(detections),
        "class_counts": cls_count,
        "ts": int(time.time() * 1000),
    })


def start_video_server(shared: "SharedFrame", host: str = "0.0.0.0", port: int = 8000,
                       jpeg_quality: int = 70):
    """在后台线程启动 uvicorn。"""
    import uvicorn
    _set_shared(shared, jpeg_quality=jpeg_quality)

    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True, name="video-server")
    thread.start()
    return thread
