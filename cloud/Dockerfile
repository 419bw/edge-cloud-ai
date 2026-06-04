# Cloud Agent Dockerfile
# 镜像：商汤 SenseNova Agent + Chroma + FastAPI

FROM python:3.11-slim AS base

# 环境变量
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

WORKDIR /app

# 系统依赖（sentence-transformers / chromadb / pypdf 需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        curl \
        && rm -rf /var/lib/apt/lists/*

# 先装依赖（利用 Docker 缓存）
COPY requirements/cloud.txt /tmp/requirements.txt
RUN pip install --upgrade pip && \
    pip install -r /tmp/requirements.txt

# 复制共享代码 + 业务代码
COPY shared/ /app/shared/
COPY cloud/ /app/cloud/

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD curl -f http://localhost:9000/health || exit 1

EXPOSE 9000

# 启动入口
CMD ["python", "-m", "cloud.start_cloud"]
