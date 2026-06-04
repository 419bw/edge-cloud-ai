"""边端代码包。

可独立运行的子模块：
- camera:    视频源（USB 摄像头 / 视频文件 / RTSP）
- detector:  YOLO 推理（PC 后端 ultralytics / Atlas 后端 pyacl）
- scheduler: 任务调度器（决定哪些任务上云）
- mqtt_client: MQTT 客户端（自动重连 + 离线缓存）
- video_server: FastAPI MJPEG 视频流服务
- main:      流水线入口
"""
