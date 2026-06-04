"""📋 任务日志页面：所有告警 + Agent 分析结果。"""

import base64
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="任务日志", page_icon="📋", layout="wide")

st.title("📋 任务日志")

st_autorefresh(interval=5000, key="event_log_refresh")

# 过滤控件
col_f1, col_f2, col_f3 = st.columns(3)
with col_f1:
    device_filter = st.text_input("设备 ID 过滤", value="")
with col_f2:
    reason_filter = st.multiselect(
        "告警原因",
        options=["behavior_analysis", "blacklist", "low_confidence", "manual", "edge_trusted"],
        default=None,
    )
with col_f3:
    limit = st.number_input("显示条数", value=50, min_value=10, max_value=500)

# 拉数据
from dashboard.utils.api import get_events
data = get_events(limit=int(limit), device_id=device_filter or None)
events = data.get("events", [])
total = data.get("total", 0)

st.markdown(f"**共 {len(events)} 条事件（总 {total} 条）**")
st.markdown("---")

if not events:
    st.info("暂无事件。请确认云端 API 正在运行，且已收到边端告警。")
else:
    # 过滤 reason
    if reason_filter:
        events = [e for e in events if e.get("reason") in reason_filter]

    # DataFrame 视图
    df = pd.DataFrame([
        {
            "时间": pd.to_datetime(e.get("ts", 0), unit="ms").strftime("%Y-%m-%d %H:%M:%S"),
            "设备": e.get("device_id", "?"),
            "帧": e.get("frame_id", ""),
            "原因": e.get("reason", "?"),
            "状态": e.get("agent_status", ""),
            "ID": e.get("id", ""),
        }
        for e in events
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("详情")
    # 详细卡片
    for e in events[:limit]:
        ts_str = pd.to_datetime(e.get("ts", 0), unit="ms").strftime("%Y-%m-%d %H:%M:%S")
        title = f"#{e.get('id', '?')} | {ts_str} | {e.get('device_id', '?')} | {e.get('reason', '?')}"
        with st.expander(title, expanded=False):
            detail_col1, detail_col2 = st.columns([1, 2])
            with detail_col1:
                st.markdown(f"**设备**: {e.get('device_id')}")
                st.markdown(f"**帧 ID**: {e.get('frame_id')}")
                st.markdown(f"**原因**: {e.get('reason')}")
                st.markdown(f"**状态**: {e.get('agent_status', '?')}")
                st.markdown("**检测结果**:")
                import json
                try:
                    dets = json.loads(e.get("detections_json", "[]"))
                    for d in dets:
                        st.write(f"  - {d.get('cls')} conf={d.get('conf', 0):.2f}")
                except Exception:
                    st.write("  (无)")
                if e.get("crop_b64"):
                    st.markdown("**裁剪图**:")
                    st.image(base64.b64decode(e["crop_b64"]), width=300)
                if e.get("thumb_b64"):
                    st.markdown("**缩略图**:")
                    st.image(base64.b64decode(e["thumb_b64"]), width=300)
            with detail_col2:
                st.markdown("**Agent 分析报告**:")
                reply = e.get("agent_reply", "")
                if reply:
                    st.markdown(reply)
                else:
                    st.info("暂无 Agent 回复")
