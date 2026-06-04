"""Streamlit Dashboard 入口（首页：系统总览）。

启动：
    streamlit run dashboard/app.py
"""

import os
import sys
from pathlib import Path

# 让 streamlit 能找到顶层 shared 包
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st


st.set_page_config(
    page_title="边云协同智能系统",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main():
    st.title("🚀 边云协同智能系统")
    st.markdown("---")

    # 侧边栏
    with st.sidebar:
        st.header("系统信息")
        st.markdown("**架构**: 边-云-管理平台")
        st.markdown("**边端**: 华为 Atlas 200I DK A2 (PC 模拟)")
        st.markdown("**云端**: 商汤 SenseNova 6.7 Flash-Lite")
        st.markdown("**RAG**: Chroma + 本地 Embedding")
        st.markdown("**通信**: MQTT (EMQX 5.6)")

        st.markdown("---")
        st.markdown("**后端 API 地址**")
        api_url = st.text_input(
            "Cloud API",
            value=os.environ.get("CLOUD_API_URL", "http://127.0.0.1:9000"),
            label_visibility="collapsed",
        )
        st.session_state["api_url"] = api_url

        st.markdown("**MQTT Broker**")
        mqtt_host = st.text_input(
            "MQTT Host", value=os.environ.get("MQTT_HOST", "127.0.0.1"),
            label_visibility="collapsed",
        )
        st.session_state["mqtt_host"] = mqtt_host
        mqtt_port = st.number_input(
            "MQTT Port", value=int(os.environ.get("MQTT_PORT", 1883)),
            min_value=1, max_value=65535, label_visibility="collapsed",
        )
        st.session_state["mqtt_port"] = int(mqtt_port)

        st.markdown("---")
        if st.button("🔄 刷新页面"):
            st.rerun()

    # 总览卡片
    from dashboard.utils.api import get_health, get_stats, get_events

    try:
        health = get_health()
        is_online = health.get("ok", False)
        agent_ready = health.get("agent_ready", False)
        consumer_connected = health.get("consumer_connected", False)
    except Exception:
        is_online = False
        agent_ready = False
        consumer_connected = False

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("🌐 云端 API", "在线" if is_online else "离线",
                  delta=None, delta_color="normal")
    with col2:
        st.metric("🤖 LLM Agent", "就绪" if agent_ready else "未就绪")
    with col3:
        st.metric("📡 MQTT 消费", "已连接" if consumer_connected else "未连接")
    with col4:
        try:
            stats = get_stats()
            n = stats.get("total_events", 0)
        except Exception:
            n = 0
        st.metric("📊 历史事件", f"{n} 条")

    st.markdown("---")

    # 最近事件预览
    st.subheader("📋 最近事件")
    try:
        events_data = get_events(limit=5)
        events = events_data.get("events", [])
        if not events:
            st.info("暂无事件。当边端发送告警时，会在这里出现。")
        else:
            for e in events:
                with st.expander(
                    f"[{e.get('ts', 0)}] {e.get('device_id', '?')} - {e.get('reason', '?')}",
                    expanded=False,
                ):
                    st.write(f"**设备**: {e.get('device_id')}")
                    st.write(f"**帧 ID**: {e.get('frame_id')}")
                    st.write(f"**原因**: {e.get('reason')}")
                    st.write(f"**检测**: {e.get('detections_json', '')[:200]}")
                    if e.get("agent_reply"):
                        st.markdown("**Agent 分析**:")
                        st.markdown(e["agent_reply"])
                    if e.get("crop_b64"):
                        st.image(_decode_b64(e["crop_b64"]), caption="告警裁剪图", width=300)
    except Exception as e:
        st.warning(f"获取事件失败: {e}")

    st.markdown("---")
    st.markdown(
        "**页面导航**：使用左侧菜单切换 实时监控 / 任务日志 / 智能助手 / 系统状态"
    )


def _decode_b64(s: str):
    """解码 base64 图像。"""
    import base64
    return base64.b64decode(s)


main()
