"""边端主进程：组装 camera → detector → (scheduler) → mqtt → (video server) 流水线。

支持运行模式（命令行 / 环境变量）：

  python -m edge.main --source auto              # 自动检测摄像头/视频
  python -m edge.main --source 0                 # 强制 USB 摄像头 0
  python -m edge.main --source video             # 强制 fallback 视频
  python -m edge.main --source sample.mp4        # 指定视频文件
  python -m edge.main --no-mqtt                  # 调试用，不连接云端
  python -m edge.main --no-display               # 无头模式（服务器/Atlas 板）

环境变量：
  EDGE_BACKEND        pc / atlas / mock
  EDGE_DEVICE_ID      自定义设备 ID
  EDGE_VIDEO_URL      RTSP/HTTP 视频流 URL（覆盖 --source）
  ENABLE_MQTT         "1"/"0"，默认 1
  ENABLE_VIDEO_SERVER "1"/"0"，默认 1
  ENABLE_SCHEDULER    "1"/"0"，默认 1
  SHOW_WINDOW         "1"/"0"，默认 1
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import time
from typing import List

import cv2
import numpy as np

# 让 python -m edge.main 能找到顶层 shared 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from edge.config import (
    CameraConfig,
    DetectorConfig,
    MqttConfig,
    VideoServerConfig,
    get_backend,
    get_device_id,
    get_model_path,
)
from edge.camera import create_source
from edge.detector import create_detector
from shared.schemas import Detection, EdgeStatus


# ============================================================
# 命令行解析
# ============================================================

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="边云协同系统 - 边端主进程")
    p.add_argument("--source", default="auto",
                   help="视频源: auto / 0 (USB) / video / <path.mp4> / rtsp://...")
    p.add_argument("--video", default=None,
                   help="fallback 视频路径（source 不可用时用）")
    p.add_argument("--conf", type=float, default=0.25, help="YOLO 置信度阈值")
    p.add_argument("--iou", type=float, default=0.45, help="YOLO NMS IoU 阈值")
    p.add_argument("--imgsz", type=int, default=640, help="YOLO 推理尺寸")
    p.add_argument("--no-mqtt", action="store_true", help="禁用 MQTT（调试用）")
    p.add_argument("--no-video-server", action="store_true", help="禁用视频流服务")
    p.add_argument("--no-scheduler", action="store_true", help="禁用任务调度器（只检测不上云）")
    p.add_argument("--no-display", action="store_true", help="无头模式，不弹窗（Atlas 板场景）")
    p.add_argument("--device-id", default=None, help="设备 ID（默认用 hostname）")
    return p.parse_args()


# ============================================================
# 绘制检测框（用于 OpenCV 弹窗）
# ============================================================

# YOLO 80 类 → 调色板（HSV → BGR）
_COLORS = np.array([
    [(i * 37 % 255), (i * 67 % 255), (i * 97 % 255)]
    for i in range(80)
], dtype=np.uint8)


def draw_detections(frame: np.ndarray, detections: List[Detection]) -> np.ndarray:
    """在画面上画检测框和标签。返回新的 frame（不修改原图）。"""
    out = frame.copy()
    for det in detections:
        x1, y1, x2, y2 = [int(v) for v in det.bbox]
        cls_id = det.cls_id if 0 <= det.cls_id < 80 else 0
        color = tuple(int(c) for c in _COLORS[cls_id])
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)

        label = f"{det.cls} {det.conf:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(out, (x1, max(0, y1 - th - 6)), (x1 + tw + 4, y1), color, -1)
        cv2.putText(out, label, (x1 + 2, y1 - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return out


# ============================================================
# 共享帧缓存（dashboard 视频流 + 主线程共享）
# ============================================================

class SharedFrame:
    """线程安全的最新帧缓存。"""
    def __init__(self):
        self._frame: np.ndarray | None = None
        self._detections: List[Detection] = []
        self._fps = 0.0
        self._lock = threading.Lock()

    def update(self, frame: np.ndarray, detections: List[Detection], fps: float):
        with self._lock:
            self._frame = frame
            self._detections = detections
            self._fps = fps

    def get(self) -> tuple[np.ndarray | None, List[Detection], float]:
        with self._lock:
            return self._frame, list(self._detections), self._fps


# ============================================================
# 主循环
# ============================================================

def main():
    args = parse_args()
    device_id = args.device_id or get_device_id()
    backend = get_backend()

    print("=" * 60)
    print(f"[edge] 设备 ID: {device_id}")
    print(f"[edge] 后端: {backend}")
    print(f"[edge] 视频源: {args.source}")
    print("=" * 60)

    # --------------------- 数据源 ---------------------
    cam_cfg = CameraConfig(fallback_video=args.video or CameraConfig().fallback_video)
    source = create_source(args.source, fallback_video=cam_cfg.fallback_video)
    print(f"[edge] 已打开数据源")

    # --------------------- 检测器 ---------------------
    det_cfg = DetectorConfig(conf_threshold=args.conf, iou_threshold=args.iou, img_size=args.imgsz)
    model_path = get_model_path()
    detector = create_detector(
        model_path=model_path,
        conf_threshold=det_cfg.conf_threshold,
        iou_threshold=det_cfg.iou_threshold,
        img_size=det_cfg.img_size,
    )
    detector.load()
    detector.warmup()
    print(f"[edge] 检测器就绪: {detector.backend_name}")

    # --------------------- 可选模块 ---------------------
    enable_mqtt = (not args.no_mqtt) and os.environ.get("ENABLE_MQTT", "1") == "1"
    enable_video_server = (not args.no_video_server) and os.environ.get("ENABLE_VIDEO_SERVER", "1") == "1"
    enable_scheduler = (not args.no_scheduler) and os.environ.get("ENABLE_SCHEDULER", "1") == "1"
    show_window = (not args.no_display) and os.environ.get("SHOW_WINDOW", "1") == "1"

    shared = SharedFrame()

    # MQTT 客户端（延迟初始化，避免 Atlas 板无 paho 时崩）
    mqtt_client = None
    mqtt_publisher = None
    if enable_mqtt:
        try:
            from edge.mqtt_client.client import EdgeMqttClient
            from edge.scheduler.upstream import UpstreamScheduler
            mqtt_cfg = MqttConfig()
            mqtt_cfg.resolve_from_env()  # 关键：从 MQTT_HOST/MQTT_PORT 环境变量读
            mqtt_client = EdgeMqttClient(mqtt_cfg, device_id=device_id)
            mqtt_client.start()
            # 告警节流间隔：可从 env 读，默认 5 秒（避免 RPM 限流）
            min_interval = float(os.environ.get("EDGE_ALERT_MIN_INTERVAL_S", "5.0"))
            scheduler = UpstreamScheduler(
                device_id=device_id,
                mqtt_client=mqtt_client,
                enabled=enable_scheduler,
                min_interval_s=min_interval,
            )
            print(f"[edge] MQTT 已连接 {mqtt_cfg.host}:{mqtt_cfg.port}")
            print(f"[edge] 告警节流: 每 {min_interval}s 最多 1 次")
        except Exception as e:
            print(f"[edge] MQTT 初始化失败: {e}，将禁用 MQTT")
            enable_mqtt = False
            mqtt_client = None
    else:
        from edge.scheduler.upstream import UpstreamScheduler  # type: ignore
        scheduler = None  # type: ignore

    # 视频流服务
    if enable_video_server:
        try:
            from edge.video_server.app import start_video_server
            from edge.config import VideoServerConfig as VSC
            vs_cfg = VSC()
            start_video_server(shared, host=vs_cfg.host, port=vs_cfg.port)
            print(f"[edge] 视频流服务: http://0.0.0.0:{vs_cfg.port}/video_feed")
        except Exception as e:
            print(f"[edge] 视频流服务启动失败: {e}，将禁用")

    # --------------------- 优雅退出 ---------------------
    stop_event = threading.Event()
    def on_signal(signum, frame):
        print(f"\n[edge] 收到信号 {signum}，正在退出...")
        stop_event.set()
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)

    # --------------------- 主循环 ---------------------
    print(f"\n[edge] 进入主循环（按 Ctrl+C 退出）")
    print(f"[edge] 显示窗口: {show_window}\n")

    fps_smooth = 0.0
    last_status_ts = 0.0
    frame_count = 0
    start_time = time.time()

    try:
        while not stop_event.is_set():
            t0 = time.time()
            frame_info = source.read()
            if frame_info is None:
                print("[edge] 视频源已结束")
                break

            frame = frame_info.frame
            # 推理
            detections = detector.infer(frame)

            # FPS 平滑
            inst_fps = 1.0 / max(1e-6, time.time() - t0)
            fps_smooth = 0.9 * fps_smooth + 0.1 * inst_fps if fps_smooth > 0 else inst_fps

            # 绘制
            vis = draw_detections(frame, detections)

            # 加 HUD：FPS + 后端 + 任务数
            hud = f"FPS: {fps_smooth:.1f}  backend: {backend}  dets: {len(detections)}"
            cv2.putText(vis, hud, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

            # 更新共享帧
            shared.update(vis, detections, fps_smooth)

            # 上报（每 5s）
            frame_count += 1
            now = time.time()
            if enable_mqtt and mqtt_client and now - last_status_ts > 5.0:
                try:
                    import psutil
                    status = EdgeStatus(
                        device_id=device_id,
                        backend=backend,
                        fps=round(fps_smooth, 2),
                        cpu_percent=psutil.cpu_percent(),
                        mem_percent=psutil.virtual_memory().percent,
                        uptime_s=int(now - start_time),
                    )
                    mqtt_client.publish_status(status)
                    last_status_ts = now
                except Exception as e:
                    print(f"[edge] status 上报失败: {e}")

            # 调度器：决定是否上云
            if enable_mqtt and scheduler and frame_info.frame_id % 5 == 0:  # 每 5 帧判一次
                try:
                    scheduler.process(detections, frame, frame_info.frame_id)
                except Exception as e:
                    print(f"[edge] scheduler 错误: {e}")

            # 弹窗
            if show_window:
                cv2.imshow("Edge-Cloud AI - Edge View", vis)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    print("\n[edge] 用户按 q 退出")
                    break
                elif key == ord("p"):
                    cv2.waitKey(0)  # 暂停

    finally:
        # 清理
        print("\n[edge] 正在清理资源...")
        source.release()
        if show_window:
            cv2.destroyAllWindows()
        if mqtt_client is not None:
            try:
                mqtt_client.stop()
            except Exception:
                pass
        print(f"[edge] 共处理 {frame_count} 帧，平均 FPS: {frame_count / max(1, time.time() - start_time):.1f}")
        print("[edge] 退出。")


if __name__ == "__main__":
    main()
