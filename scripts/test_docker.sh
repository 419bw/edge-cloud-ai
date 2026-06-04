#!/usr/bin/env bash
# Docker 部署 + 测试完整流程
# 用法：bash scripts/test_docker.sh

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "==============================================="
echo "  边云协同系统 - Docker 一键部署测试"
echo "==============================================="

# 1. 检查 Docker
echo -e "\n[1/5] 检查 Docker 环境..."
if ! command -v docker &> /dev/null; then
    echo "❌ 未安装 Docker，请先装 Docker Desktop"
    exit 1
fi
docker info > /dev/null 2>&1 || {
    echo "❌ Docker 未运行，请启动 Docker Desktop"
    exit 1
}
echo "  ✓ Docker 已就绪"

# 2. 检查 .env
echo -e "\n[2/5] 检查环境变量..."
if [ ! -f deploy/.env ]; then
    echo "  ⚠️  deploy/.env 不存在，从示例创建"
    cp deploy/.env.example deploy/.env
    echo "  请编辑 deploy/.env 填入真实 API Key"
    exit 1
fi
if grep -q "sk-your" deploy/.env 2>/dev/null; then
    echo "  ⚠️  deploy/.env 仍是示例 Key，请填入真实 SENSENOVA_API_KEY"
    echo "  提示：用记事本打开 deploy/.env 修改"
    exit 1
fi
echo "  ✓ deploy/.env 已配置"

# 3. 构建镜像
echo -e "\n[3/5] 构建 Docker 镜像（首次约 5-10 分钟）..."
cd deploy
docker compose build --parallel 2>&1 | tail -20
cd ..

# 4. 启动服务
echo -e "\n[4/5] 启动服务..."
cd deploy
docker compose up -d
echo "  ✓ 服务已启动"

# 等待 Cloud API 就绪
echo -e "\n[等待 Cloud API 就绪]..."
for i in {1..30}; do
    if curl -sf http://127.0.0.1:9000/health > /dev/null 2>&1; then
        echo "  ✓ Cloud API 已就绪"
        break
    fi
    sleep 2
    echo -n "."
done

# 5. 跑测试
echo -e "\n[5/5] 端到端测试..."
echo "  启动 dashboard:  http://localhost:8501"
echo "  视频流:          http://localhost:8000/video_feed"
echo "  Cloud API:       http://localhost:9000/health"
echo "  EMQX 控制台:     http://localhost:18083 (admin/public)"
echo ""
echo "  用真实图片测试："
echo "  bash scripts/test_docker_image.sh /path/to/your.jpg"
echo ""
echo "  查看日志："
echo "  cd deploy && docker compose logs -f agent"

cd ..
