"""📹 实时监控页面：边端摄像头实时画面 + YOLO 检测框。

用 streamlit-autorefresh 拉单帧（/snapshot）+ 显示 stats，避免 MJPEG 长连接
在 Streamlit iframe 里被 sandbox 掐断。
"""

import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="实时监控", page_icon="📹", layout="wide")

st.title("📹 实时监控")

# 边端配置
st.sidebar.subheader("边端地址")
edge_host = st.sidebar.text_input("Edge Host", value=os.environ.get("EDGE_HOST", "127.0.0.1"))
edge_port = st.sidebar.number_input("Edge Port", value=int(os.environ.get("EDGE_PORT", 8000)),
                                     min_value=1, max_value=65535)

# 自动刷新（每 1.5 秒）— 拉新帧 + 拉新 stats
st_autorefresh(interval=1500, key="live_monitor_refresh")

# 后端 / 健康
edge_base = f"http://{edge_host}:{edge_port}"
edge_online = False
edge_stats = {}

try:
    r = requests.get(f"{edge_base}/health", timeout=1.5)
    if r.status_code == 200:
        edge_online = True
        edge_stats = r.json()
except Exception:
    edge_online = False

# 顶部状态条
if edge_online:
    st.success(
        f"✓ 边端在线  |  FPS: {edge_stats.get('fps', 0):.1f}  |  "
        f"后端: {os.environ.get('EDGE_BACKEND', 'pc')}"
    )
else:
    st.error(f"✗ 边端离线 ({edge_base})")
    st.info("请确认边端已启动：`python pc_simulator/start_edge_simulator.py --headless`")
    st.stop()

st.markdown("---")

col1, col2 = st.columns([3, 1])

with col1:
    st.subheader("实时画面")
    # 关键：直接用 st.image 拉 /snapshot 单帧（streamlit-autorefresh 触发 rerun 自动刷新）
    # + 加一个 cache-busting 时间戳避免浏览器缓存
    ts = int(time.time() * 1000)
    snapshot_url = f"{edge_base}/snapshot?t={ts}"
    try:
        img_resp = requests.get(snapshot_url, timeout=2.0)
        if img_resp.status_code == 200 and img_resp.content:
            st.image(img_resp.content, caption=f"边端实时画面（{ts // 1000}）", width="stretch")
        else:
            st.warning(f"拉帧失败：HTTP {img_resp.status_code}")
    except Exception as e:
        st.error(f"拉帧失败: {e}")

    # 下方小字提示
    st.caption(f"🔄 每 1.5 秒自动刷新 · 直接视频流: `{edge_base}/video_feed`")

with col2:
    st.subheader("📊 实时统计")
    try:
        r = requests.get(f"{edge_base}/stats", timeout=1.5)
        if r.status_code == 200:
            data = r.json()
            st.metric("FPS", f"{data.get('fps', 0):.1f}")
            st.metric("检测目标数", data.get("num_detections", 0))
            cls_counts = data.get("class_counts", {})
            if cls_counts:
                st.markdown("**类别计数**:")
                for cls, count in sorted(cls_counts.items(), key=lambda x: -x[1]):
                    st.write(f"  - {cls}: {count}")
            else:
                st.info("暂无目标")
        else:
            st.warning(f"边端返回 {r.status_code}")
    except Exception as e:
        st.error(f"无法连接边端: {e}")

st.markdown("---")
st.subheader("📡 实时告警（MQTT 订阅）")

from dashboard.utils.mqtt_sub import start_subscriber, get_buffer

if "alert_buffer" not in st.session_state:
    mqtt_host = os.environ.get("MQTT_HOST", "127.0.0.1")
    mqtt_port = int(os.environ.get("MQTT_PORT", 1883))
    buf = start_subscriber(host=mqtt_host, port=mqtt_port)
    st.session_state["alert_buffer"] = buf
    time.sleep(1.5)

buf = st.session_state.get("alert_buffer")
if buf is not None:
    recent = buf.recent(10)
    if not recent:
        st.info("暂无告警。触发条件：黑名单目标 / 低置信度 / 行为分析等")
    else:
        for alert in reversed(recent):
            ts_ms = alert.get("ts", 0)
            ts_str = time.strftime("%H:%M:%S", time.localtime(ts_ms / 1000)) if ts_ms else "?"
            with st.expander(
                f"[{ts_str}] {alert.get('device_id', '?')} - {alert.get('reason', '?')}",
                expanded=False,
            ):
                st.write(f"**设备**: {alert.get('device_id')}")
                st.write(f"**帧 ID**: {alert.get('frame_id')}")
                st.write(f"**原因**: {alert.get('reason')}")
                if alert.get("crop_b64"):
                    import base64
                    st.image(base64.b64decode(alert["crop_b64"]), width=300, caption="告警裁剪图")
else:
    st.warning("MQTT 订阅器未启动")
