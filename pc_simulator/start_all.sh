#!/usr/bin/env bash
# PC 端一键启动脚本（不依赖 Atlas 板）
# 用法：bash pc_simulator/start_all.sh
#
# 同时启动：
#   1. EMQX (Docker)        - MQTT broker
#   2. 边缘模拟器            - PC 后端 YOLOv8
#   3. Dashboard (Streamlit) - 管理平台
#
# 完成后访问 http://localhost:8501 看 dashboard。

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "==============================================="
echo " 边云协同系统 - PC 一键演示"
echo "==============================================="
echo "项目根目录: $PROJECT_ROOT"
echo

# -------------------- 1. 检查 Python 依赖 --------------------
echo "[1/4] 检查 Python 依赖..."
python -c "import cv2, ultralytics, paho.mqtt.client, fastapi, uvicorn, streamlit" 2>/dev/null || {
    echo "  缺少依赖，开始安装..."
    pip install -r requirements/edge.txt
    pip install -r requirements/dashboard.txt
}

# -------------------- 2. 启动 EMQX --------------------
echo
echo "[2/4] 启动 EMQX MQTT Broker..."
if command -v docker &> /dev/null; then
    if ! docker ps | grep -q emqx; then
        docker run -d --name emqx \
            -p 1883:1883 -p 18083:18083 \
            -e EMQX_ALLOW_ANONYMOUS=true \
            emqx/emqx:5.6 2>/dev/null || {
            echo "  Docker 启动 EMQX 失败，将以无 MQTT 模式继续"
            NO_MQTT=1
        }
    else
        echo "  EMQX 已在运行"
    fi
else
    echo "  未安装 Docker，跳过 EMQX（将以无 MQTT 模式继续）"
    NO_MQTT=1
fi

# -------------------- 3. 启动边缘模拟器 --------------------
echo
echo "[3/4] 启动边缘模拟器（PC 后端 YOLOv8）..."
if [ -n "$NO_MQTT" ]; then
    PYTHONUNBUFFERED=1 python pc_simulator/start_edge_simulator.py --no-mqtt --headless &
    EDGE_PID=$!
else
    PYTHONUNBUFFERED=1 python pc_simulator/start_edge_simulator.py --headless &
    EDGE_PID=$!
fi
echo "  边缘进程 PID: $EDGE_PID"

# 等几秒让边缘端起来
sleep 5

# -------------------- 4. 启动 Dashboard --------------------
echo
echo "[4/4] 启动 Streamlit Dashboard..."
PYTHONUNBUFFERED=1 streamlit run dashboard/app.py --server.port 8501 --server.address 0.0.0.0 &
DASH_PID=$!
echo "  Dashboard PID: $DASH_PID"

# -------------------- 等待 + 清理 --------------------
echo
echo "==============================================="
echo " ✅ 全部启动完成！"
echo " - Dashboard: http://localhost:8501"
echo " - 视频流:    http://localhost:8000/video_feed"
echo " - EMQX:      http://localhost:18083 (admin/public)"
echo "==============================================="
echo
echo "按 Ctrl+C 退出..."

trap "echo '正在清理...'; kill $EDGE_PID $DASH_PID 2>/dev/null; exit 0" SIGINT SIGTERM
wait
