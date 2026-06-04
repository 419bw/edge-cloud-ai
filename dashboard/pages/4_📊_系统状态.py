"""📊 系统状态页面：资源占用、连接状态、历史趋势。"""

import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="系统状态", page_icon="📊", layout="wide")

st.title("📊 系统状态")

st_autorefresh(interval=3000, key="system_status_refresh")

# 边端地址
edge_host = os.environ.get("EDGE_HOST", "127.0.0.1")
edge_port = int(os.environ.get("EDGE_PORT", 8000))

# 状态卡片
st.subheader("服务状态")
col1, col2, col3, col4 = st.columns(4)

from dashboard.utils.api import get_health, get_stats, get_events

# 云端
with col1:
    health = get_health()
    is_ok = health.get("ok", False)
    st.metric("🌐 云端 API", "在线" if is_ok else "离线",
              delta=health.get("error", None) if not is_ok else None)

# Agent
with col2:
    agent_ok = health.get("agent_ready", False)
    st.metric("🤖 LLM Agent", "就绪" if agent_ok else "未就绪")

# MQTT
with col3:
    mqtt_ok = health.get("consumer_connected", False)
    st.metric("📡 MQTT 消费", "已连接" if mqtt_ok else "未连接")

# 边端
with col4:
    import requests
    try:
        r = requests.get(f"http://{edge_host}:{edge_port}/health", timeout=1.5)
        edge_ok = r.json().get("ok", False) if r.status_code == 200 else False
    except Exception:
        edge_ok = False
    st.metric("🖥️ 边端服务", "在线" if edge_ok else "离线")

st.markdown("---")

# 边端详细
st.subheader("边端详细")
import requests
try:
    r = requests.get(f"http://{edge_host}:{edge_port}/stats", timeout=1.5)
    if r.status_code == 200:
        stats = r.json()
        ec1, ec2, ec3 = st.columns(3)
        with ec1:
            st.metric("FPS", f"{stats.get('fps', 0):.1f}")
        with ec2:
            st.metric("检测目标", stats.get("num_detections", 0))
        with ec3:
            cls_counts = stats.get("class_counts", {})
            top = max(cls_counts.items(), key=lambda x: x[1]) if cls_counts else ("-", 0)
            st.metric("最多类别", f"{top[0]} ({top[1]})")
    else:
        st.warning(f"边端返回 {r.status_code}")
except Exception as e:
    st.error(f"无法连接边端: {e}")

st.markdown("---")

# 事件统计
st.subheader("📈 事件统计")
events_data = get_events(limit=200)
events = events_data.get("events", [])
total = events_data.get("total", 0)

es1, es2, es3, es4 = st.columns(4)
with es1:
    st.metric("历史事件总数", total)
with es2:
    from collections import Counter
    reason_counter = Counter(e.get("reason", "unknown") for e in events)
    top_reason = reason_counter.most_common(1)
    st.metric("最常见原因", f"{top_reason[0][0]}" if top_reason else "-",
              delta=f"{top_reason[0][1]} 次" if top_reason else None)
with es3:
    devices = set(e.get("device_id") for e in events)
    st.metric("设备数", len(devices))
with es4:
    ok_count = sum(1 for e in events if e.get("agent_status") == "ok")
    ok_rate = (ok_count / len(events) * 100) if events else 0
    st.metric("Agent 成功率", f"{ok_rate:.0f}%" if events else "-")

# 原因分布
if events:
    import pandas as pd
    st.markdown("**告警原因分布（最近 200 条）**")
    reason_df = pd.DataFrame([
        {"原因": r, "次数": c} for r, c in reason_counter.most_common()
    ])
    st.bar_chart(reason_df.set_index("原因"))

st.markdown("---")
st.subheader("🔧 系统信息")

info_col1, info_col2 = st.columns(2)
with info_col1:
    st.markdown("**云端 API**")
    st.code(f"{os.environ.get('CLOUD_API_URL', 'http://127.0.0.1:9000')}", language="bash")
    st.markdown("**MQTT Broker**")
    st.code(f"{os.environ.get('MQTT_HOST', '127.0.0.1')}:{os.environ.get('MQTT_PORT', 1883)}", language="bash")
with info_col2:
    st.markdown("**边端服务**")
    st.code(f"http://{edge_host}:{edge_port}", language="bash")
    st.markdown("**LLM 模型**")
    st.code(f"{os.environ.get('SENSENOVA_MODEL', 'sensenova-6.7-flash-lite')}", language="bash")
