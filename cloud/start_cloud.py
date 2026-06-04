"""云端服务启动脚本（同时拉起 API + MQTT 消费者）。

用法：
    python -m cloud.start_cloud
"""

import logging
import os
import sys
import threading
import time
from pathlib import Path

# 把项目根加到 sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("start_cloud")


def main():
    # 加载 .env
    env_path = PROJECT_ROOT / "deploy" / ".env"
    if env_path.exists():
        from dotenv import load_dotenv
        load_dotenv(env_path)
        logger.info(f"已加载环境变量: {env_path}")

    # 检查 API Key
    if not os.environ.get("SENSENOVA_API_KEY"):
        logger.warning("⚠️  SENSENOVA_API_KEY 未设置，云端 LLM 不可用")
        logger.warning("   请在 deploy/.env 中填入，或 export SENSENOVA_API_KEY=sk-xxx")

    # 1. 初始化数据库
    from cloud.db.events import EventDB
    db = EventDB()
    logger.info(f"✓ 事件数据库就绪（{db.count_events()} 条历史事件）")

    # 2. 初始化 Agent
    from cloud.agent.chain import EdgeCloudAgent
    try:
        agent = EdgeCloudAgent()
        logger.info("✓ 云端 Agent 就绪")
    except Exception as e:
        logger.error(f"✗ Agent 初始化失败: {e}")
        agent = None

    # 3. 启动 MQTT 消费者
    from cloud.bridge.mqtt_consumer import MqttAlertConsumer
    mqtt_host = os.environ.get("MQTT_HOST", "127.0.0.1")
    mqtt_port = int(os.environ.get("MQTT_PORT", 1883))

    consumer = None
    if agent is not None:
        def on_alert(alert_dict):
            """处理告警：调 Agent + 存库。"""
            logger.info(f"[bridge] 收到告警: {alert_dict.get('device_id')} {alert_dict.get('reason')}")
            try:
                reply = agent.analyze_alert(alert_dict)
                db.insert_event(alert_dict, agent_reply=reply, agent_status="ok")
                logger.info(f"[bridge] Agent 回复: {reply[:100]}...")
                return reply
            except Exception as e:
                logger.error(f"[bridge] Agent 失败: {e}")
                db.insert_event(alert_dict, agent_reply=None, agent_status=f"error: {e}")
                return f"[错误] {e}"

        consumer = MqttAlertConsumer(host=mqtt_host, port=mqtt_port, on_alert=on_alert)
        if consumer.start():
            logger.info(f"✓ MQTT 消费者已连接 {mqtt_host}:{mqtt_port}")
        else:
            logger.warning(f"⚠️  MQTT 消费者未连上 {mqtt_host}:{mqtt_port}，将重试")
            # 后台重试
            def _retry():
                while True:
                    time.sleep(5)
                    try:
                        if consumer._client is not None:
                            consumer._client.reconnect()
                    except Exception:
                        pass
            threading.Thread(target=_retry, daemon=True).start()

    # 4. 启动 FastAPI
    from cloud.api.server import set_agent, set_db, set_consumer, start_server_background
    set_agent(agent)
    set_db(db)
    set_consumer(consumer)

    api_host = os.environ.get("API_HOST", "0.0.0.0")
    api_port = int(os.environ.get("API_PORT", 9000))
    start_server_background(host=api_host, port=api_port)
    logger.info(f"✓ Cloud API 已启动: http://{api_host}:{api_port}")
    logger.info("  - GET  /health")
    logger.info("  - GET  /events")
    logger.info("  - POST /chat")
    logger.info("  - POST /alerts")

    logger.info("")
    logger.info("=" * 60)
    logger.info("  云端服务已就绪，启动 Dashboard：")
    logger.info("  streamlit run dashboard/app.py")
    logger.info("=" * 60)
    logger.info("")

    # 阻塞主线程
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("收到 Ctrl+C，正在退出...")
        if consumer:
            consumer.stop()
        sys.exit(0)


if __name__ == "__main__":
    main()
