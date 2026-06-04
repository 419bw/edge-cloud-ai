#!/usr/bin/env bash
# 用真实图片测试 Docker 部署的 Agent
# 用法：bash scripts/test_docker_image.sh <图片路径> [reason] [cls]

set -e

IMAGE_PATH="${1:-}"
REASON="${2:-behavior_analysis}"
CLS="${3:-person}"

if [ -z "$IMAGE_PATH" ] || [ ! -f "$IMAGE_PATH" ]; then
    echo "用法: $0 <图片路径> [reason] [cls]"
    echo "示例: $0 ~/Pictures/cat.jpg blacklist knife"
    exit 1
fi

cd "$(dirname "${BASH_SOURCE[0]}")/.."

echo "=== 用真实图片测试 ==="
echo "图片: $IMAGE_PATH"
echo "原因: $REASON"
echo "类别: $CLS"
echo

# 方式 1: 直接调容器内 Cloud API
# (在容器间互调用,网络是 edge-cloud-net)
if command -v docker &> /dev/null; then
    echo "--- 方式 1: 通过 Docker 网络调用容器内 Agent ---"
    docker exec edge-cloud-agent python -c "
import sys, os, base64, time, json
sys.path.insert(0, '/app')
os.environ['SENSENOVA_API_KEY'] = open('/etc/sensennova_key', 'r').read().strip() if os.path.exists('/etc/sensennova_key') else os.environ.get('SENSENOVA_API_KEY', '')

from cloud.agent.chain import EdgeCloudAgent

img_bytes = open('$IMAGE_PATH', 'rb').read()
img_b64 = base64.b64encode(img_bytes).decode('ascii')

# 缩放到 224 作为 crop
from PIL import Image
import io
img = Image.open(io.BytesIO(img_bytes))
img.thumbnail((224, 224), Image.LANCZOS)
buf = io.BytesIO()
img.save(buf, 'JPEG', quality=80)
crop_b64 = base64.b64encode(buf.getvalue()).decode('ascii')

agent = EdgeCloudAgent()
alert = {
    'device_id': 'docker-test',
    'ts': int(time.time() * 1000),
    'frame_id': 1,
    'reason': '$REASON',
    'detections': [
        {'cls': '$CLS', 'cls_id': 0, 'conf': 0.92, 'bbox': [10, 10, 200, 200]}
    ],
    'crop_b64': crop_b64,
    'thumb_b64': crop_b64,
}
reply = agent.analyze_alert(alert)
print(reply)
" 2>&1 | tail -50
else
    echo "--- 方式 2: 从宿主机调 Cloud API ---"
    source .venv/Scripts/activate 2>/dev/null || source .venv/bin/activate
    python scripts/test_with_real_image.py --image "$IMAGE_PATH" --reason "$REASON" --cls "$CLS"
fi
