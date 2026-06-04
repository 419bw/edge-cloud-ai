# Edge Simulator Dockerfile
# 镜像：YOLOv8 PC 后端 + MQTT 上报 + 视频流服务

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

WORKDIR /app

# OpenCV 需要 libgl1
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libgl1 \
        libglib2.0-0 \
        curl \
        && rm -rf /var/lib/apt/lists/*

COPY requirements/edge.txt /tmp/requirements.txt
RUN pip install --upgrade pip && pip install -r /tmp/requirements.txt

# 复制所有需要的代码
COPY shared/ /app/shared/
COPY edge/ /app/edge/
COPY pc_simulator/ /app/pc_simulator/

# 默认 PC 模式（无 Atlas 板时）
ENV EDGE_BACKEND=pc
ENV ENABLE_MQTT=1
ENV ENABLE_VIDEO_SERVER=1
ENV SHOW_WINDOW=0
ENV PYTHONPATH=/app

EXPOSE 8000

# 默认用 headless + video 模式（容器里没摄像头）
CMD ["python", "-m", "pc_simulator.start_edge_simulator", "--video", "--headless"]
