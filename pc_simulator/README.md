# PC 边缘模拟器

无需 Atlas 板，在普通 PC 上就能跑通整个边云协同链路。

## 一键启动

```bash
cd edge-cloud-ai
bash pc_simulator/start_all.sh
```

脚本会自动：
1. 检查 Python 依赖
2. 启动 EMQX（Docker）
3. 启动 PC 边缘模拟器（YOLOv8n CPU 推理）
4. 启动 Streamlit Dashboard

打开浏览器：http://localhost:8501

## 单独启动边缘模拟器

```bash
# 自动模式：有 USB 摄像头就用 USB，没有就 fallback 到 sample.mp4
python pc_simulator/start_edge_simulator.py

# 强制视频模式（不需要摄像头）
python pc_simulator/start_edge_simulator.py --video

# 无头模式（不弹窗，常用于服务器）
python pc_simulator/start_edge_simulator.py --headless

# 不连接 MQTT（纯本地调试）
python pc_simulator/start_edge_simulator.py --no-mqtt
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `EDGE_BACKEND` | `pc` | 固定为 pc，不要改 |
| `EDGE_DEVICE_ID` | `hostname` | 设备 ID |
| `ENABLE_MQTT` | `1` | 是否连接云端 MQTT |
| `ENABLE_VIDEO_SERVER` | `1` | 是否开 MJPEG 视频流 |
| `ENABLE_SCHEDULER` | `1` | 是否启用任务调度器 |
| `SHOW_WINDOW` | `1` | 是否弹窗显示画面 |

## 性能参考（CPU only）

| 后端 | 模型 | 帧率 | 适用场景 |
|------|------|------|----------|
| PC 模式 | YOLOv8n 640 | 5-8 FPS | 答辩演示 / 无板开发 |
| PC 模式 + GPU | YOLOv8n 640 | 50-100 FPS | 桌面级开发 |

## 摄像头未连接时的行为

1. `--source auto` 先尝试打开 USB 摄像头
2. 失败 → 自动 fallback 到 `scripts/demo_data/sample.mp4`（需要先下载）
3. 视频文件循环回放，FPS 与原视频一致

下载示例视频：
```bash
mkdir -p scripts/demo_data
# 任选一个公开的监控视频片段
curl -L -o scripts/demo_data/sample.mp4 https://example.com/some-video.mp4
```
