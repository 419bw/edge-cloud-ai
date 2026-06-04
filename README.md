# 边云协同智能系统 (Edge-Cloud Collaborative AI)

> 《计算机系统综合实习》课程设计  
> 简单任务边缘处理，复杂任务云端决策

![架构](docs/architecture.png)

## 系统组成

| 组件 | 技术栈 | 部署位置 |
|------|--------|----------|
| **边端 Edge** | 华为 Atlas 200I DK A2 (昇腾 310B NPU) + YOLOv8n OM / PC 模拟 (ultralytics) | 现场 |
| **MQTT Broker** | EMQX 5.6 (Docker) | 云端/PC |
| **云端 Agent** | LangChain 风格 + **商汤 SenseNova 6.7 Flash-Lite** (多模态) + Tavily + Chroma RAG | 云端 (Docker/本机) |
| **管理平台** | Streamlit 1.35+ (4 页面) | 浏览器 |

## ✨ 核心特性

- ✅ **边云协同**：YOLO 简单任务（计数/存在性）在边端完成，复杂任务（行为分析/场景理解）上云
- ✅ **多模态云端大脑**：商汤 SenseNova 6.7 Flash-Lite 一个模型统一处理文本+图像
- ✅ **完整工具链**：联网搜索 (Tavily) + 知识库 (Chroma RAG) + 边端指令下发 (MQTT)
- ✅ **双后端切换**：PC 模式（ultralytics，~17 FPS） ↔ Atlas 模式（pyacl NPU，~22 FPS）
- ✅ **零外部依赖测试**：纯 Python 断言，116+ 单元测试
- ✅ **生产级 MQTT**：自动重连 + 离线消息缓存 + QoS 分级
- ✅ **可视化管理**：Streamlit 4 页面（实时监控/任务日志/智能助手/系统状态）

## 项目结构

```
edge-cloud-ai/
├── shared/                # 跨边-云-管理平台的常量与数据模型
├── edge/                  # 边端代码
│   ├── camera/            # USB摄像头 / 视频文件 / RTSP
│   ├── detector/          # YOLO 双后端（pc/atlas/mock）
│   ├── scheduler/         # 任务调度器（简单/复杂任务判定）
│   ├── mqtt_client/       # paho-mqtt 自动重连
│   ├── video_server/      # FastAPI MJPEG 流
│   └── main.py            # 主进程
├── pc_simulator/          # PC 一键演示脚本
├── cloud/                 # 云端服务
│   ├── agent/             # LLM 工厂 + Agent 主链
│   │   ├── llm_factory.py # 商汤 SenseNova 客户端
│   │   ├── chain.py       # 多模态 Agent + function calling
│   │   └── tools/         # Tavily / RAG / MQTT
│   ├── api/               # FastAPI  (:9000)
│   ├── bridge/            # MQTT 消费者
│   ├── rag/               # RAG 摄入脚本
│   ├── db/                # SQLite 事件库
│   └── start_cloud.py     # 一键启动
├── dashboard/             # Streamlit 4 页面 (:8501)
│   ├── app.py             # 首页
│   ├── pages/             # 4 个分页
│   └── utils/             # API/MQTT 工具
├── deploy/                # Docker Compose + .env
├── tests/                 # 116+ 回归测试
├── models/                # YOLO 权重
└── requirements/          # 分模块依赖
```

## 🚀 一键复现指南

### 0. 环境要求

- Python 3.11+
- Windows / Linux / macOS
- 可选：Docker（用于 EMQX）

### 1. 创建虚拟环境

```bash
cd edge-cloud-ai
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate
```

### 2. 安装依赖

```bash
pip install -r requirements/edge.txt        # 边端
pip install -r requirements/cloud.txt       # 云端
pip install -r requirements/dashboard.txt   # Dashboard
```

### 3. 配置环境变量

```bash
# 复制样例
cp deploy/.env.example deploy/.env

# 编辑 deploy/.env 填入真实 API Key
# SENSENOVA_API_KEY=sk-your-real-key
# TAVILY_API_KEY=tvly-your-real-key（可选）
```

### 4. 启动 EMQX（可选，没 EMQX 也能 demo）

```bash
docker run -d --name emqx \
    -p 1883:1883 -p 18083:18083 \
    -e EMQX_ALLOW_ANONYMOUS=true \
    emqx/emqx:5.6
```

### 5. 启动云端服务

```bash
python -m cloud.start_cloud
# ✓ 事件数据库就绪
# ✓ 云端 Agent 就绪
# ✓ Cloud API 已启动: http://0.0.0.0:9000
```

### 6. 启动 Dashboard（新终端）

```bash
streamlit run dashboard/app.py
# 浏览器打开 http://localhost:8501
```

### 7. 启动边缘模拟器（新终端）

```bash
# 自动模式：有 USB 摄像头就用，没有就 fallback 视频
python pc_simulator/start_edge_simulator.py

# 强制视频模式（无需摄像头）
python pc_simulator/start_edge_simulator.py --video
```

### 8. 端到端测试

```bash
# 发一条 HTTP 告警测试 Agent
python -c "
import requests, time, base64, io
from PIL import Image
img = Image.new('RGB', (224, 224), (180, 50, 50))
buf = io.BytesIO(); img.save(buf, 'JPEG')
crop = base64.b64encode(buf.getvalue()).decode()
r = requests.post('http://127.0.0.1:9000/alerts', json={
    'device_id': 'demo', 'ts': int(time.time()*1000), 'frame_id': 1,
    'reason': 'blacklist', 'detections': [{'cls':'knife','cls_id':43,'conf':0.78,'bbox':[80,80,180,180]}],
    'crop_b64': crop, 'thumb_b64': crop,
})
print(r.json()['reply'][:300])
"

# 浏览器打开 http://localhost:8501 查看 Dashboard
```

## 🧪 回归测试

```bash
# 跑所有测试（116+ 用例，0 依赖）
python tests/run_all.py

# 只跑某个模块
python tests/run_all.py --module tests.test_scheduler
```

## 📊 任务分工（核心设计）

| 任务类型 | 在哪跑 | 判定规则 | 示例 |
|---------|--------|----------|------|
| 存在性检测 | 边端 YOLO | "画面里有没有 X" | 有人/无人 |
| 目标计数 | 边端 YOLO | "画面里有几个 X" | 人数计数 |
| 类别识别 | 边端 YOLO | "这个目标是什么" | 人/车/狗 |
| **行为分析** | **云端 Nova** | "目标在做什么" | 摔倒/聚集/攀爬 |
| **场景理解** | **云端 Nova** | "画面里发生什么" | 老人摔倒 |
| **意图推断** | **云端 Nova** | "是否需要干预" | 安全评估 |
| 低置信度复核 | 云端 Nova | YOLO conf < 0.4 | 边端不确定 |
| 黑名单组合 | 云端 Nova | knife/gun/fire | 立即上云 |

**判定优先级**（`edge/scheduler/upstream.py`）：
1. 黑名单（knife/scissors/fire）→ 立即上云
2. 低置信度 < 0.4 → 云端复核
3. 高置信度 + 可信类别 → 边端自己处理
4. 行为类别 (person/cat/dog) → 云端分析
5. 默认 → 边端处理

## 🛠️ 关键技术决策

| 场景 | 选型 | 理由 |
|------|------|------|
| 边端后端 | PC: ultralytics / Atlas: pyacl | 一套代码两套推理 |
| 通信协议 | MQTT (EMQX 5.6) | 轻量、发布订阅、Dashboard 自带 |
| 云端 LLM | 商汤 SenseNova 6.7 Flash-Lite | 国产、便宜、多模态、OpenAI 协议 |
| 联网搜索 | Tavily | AI 优化、免费 1000 次/月 |
| 向量库 | Chroma 0.5 | 嵌入式、零部署 |
| 前端 | Streamlit 1.35 | 纯 Python，4 页面 0 JS |
| 测试 | 纯 Python 断言 | 0 依赖、跨平台 |

## 📈 性能参考

| 模式 | 推理 | FPS | 备注 |
|------|------|-----|------|
| PC 模式 (CPU) | YOLOv8n 640 | 5-17 FPS | 取决于 CPU |
| PC 模式 (GPU) | YOLOv8n 640 | 50-100+ FPS | 推荐用于开发 |
| Atlas 模式 | YOLOv8n OM | 15-22 FPS | NPU 加速 |
| 云端 LLM | SenseNova 6.7 | 2-5s/响应 | 含图片+function calling |

## 📚 实施进度

- [x] **Day 0** 项目骨架 + PC 模拟模式（无需 Atlas 板）
- [x] **阶段 1** 边端 YOLO 双后端 + MJPEG 视频流服务
- [x] **阶段 2** MQTT 边云通信 + 任务调度器
- [x] **阶段 3** 云端 LLM Agent (商汤 Nova) + RAG + 工具
- [x] **阶段 4** Streamlit 4 页面管理平台
- [x] **阶段 5** 整合测试 + 文档 + 报告

## 🔐 安全注意

- ⚠️ **SENSENOVA_API_KEY** 必须放在 `deploy/.env`（已 gitignore），**绝不提交到 git**
- 课程演示用可开 EMQX 匿名访问（`EMQX_ALLOW_ANONYMOUS=true`），生产环境务必加 ACL

## 📞 故障排查

| 现象 | 排查 |
|------|------|
| `ModuleNotFoundError: ultralytics` | `pip install -r requirements/edge.txt` |
| 云端 503 | 检查 SENSENOVA_API_KEY 是否设置 |
| 边端连不上 | 检查 EDGE_BACKEND 是否正确（pc/atlas） |
| Dashboard 空白 | 检查 CLOUD_API_URL 环境变量 |
| 中文乱码 | Windows 终端 `chcp 65001` |

## 📄 课程设计文档

- 完整实现计划：`C:\Users\z1950\.claude\plans\linux-ancient-scroll.md`
- 系统架构图：`docs/architecture.png`
- API 文档：`docs/API.md`
- 复现指南：`docs/复现指南.md`
- 课程报告：`reports/报告.pdf`
- 海报：`reports/海报.pptx`

## 🐳 Docker 一键部署

**前提**：Docker Desktop + 镜像加速器（见 [docs/踩坑记录.md](docs/踩坑记录.md) #1）

```bash
# 1. 准备 .env
cp deploy/.env.example deploy/.env
# 编辑 deploy/.env 填入 SENSENOVA_API_KEY

# 2. 准备模型（避免容器内下载）
python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"
mv yolov8n.pt models/

# 3. 一键启动
cd deploy
docker compose up -d --build
# 首次构建约 10-15 分钟（要装 PyTorch）

# 4. 等待就绪
curl -s http://127.0.0.1:9000/health

# 5. 浏览器打开
# Dashboard:    http://localhost:8501
# 视频流:       http://localhost:8000/video_feed
# Cloud API:    http://localhost:9000
# EMQX 控制台:  http://localhost:18083 (admin/public)

# 6. 真实图片测试
cd ..
source .venv/Scripts/activate
python scripts/test_with_real_image.py --image your_photo.jpg

# 7. 停止
cd deploy && docker compose down
```

**架构图**：

```
┌────────────────────────────────────────────────────────┐
│              edge-cloud-net (Docker bridge)            │
├────────────────────────────────────────────────────────┤
│ emqx  ─┐  chroma  ─┐  agent  ─┐  dashboard ─┐         │
│  :1883 │  :8000    │  :9000  │  :8501     │         │
│        ▼           ▼          ▼             │         │
│       MQTT 消费者 ← Agent 看图分析 → Dashboard 展示     │
│                                                  ┌────┴┐
│  edge  ── 挂载 ──→  scripts/demo_data + models  │edge │
│  :8000  YOLOv8+MQTT+MJPEG                       │     │
└──────────────────────────────────────────────────┴─────┘
```

详细 Docker 部署文档：[docs/复现指南.md](docs/复现指南.md)  
开发踩坑记录：[docs/踩坑记录.md](docs/踩坑记录.md)

