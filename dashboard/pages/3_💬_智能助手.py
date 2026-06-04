"""💬 智能助手页面：与云端 Agent 对话。"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

st.set_page_config(page_title="智能助手", page_icon="💬", layout="wide")

st.title("💬 智能助手")
st.caption("基于商汤 SenseNova 6.7 Flash-Lite 的多模态大模型，可看图、联网搜索、查知识库")

# 初始化 chat history
if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat_disabled" not in st.session_state:
    st.session_state.chat_disabled = False

# 顶栏
col1, col2, col3 = st.columns([1, 1, 4])
with col1:
    if st.button("🗑️ 清空对话"):
        st.session_state.messages = []
        from dashboard.utils.api import clear_chat
        clear_chat()
        st.rerun()
with col2:
    if st.button("🔄 重新连接"):
        from dashboard.utils.api import get_health
        health = get_health()
        if health.get("ok"):
            st.success("✓ API 在线")
        else:
            st.error("✗ API 离线")
        st.rerun()

st.markdown("---")

# 渲染历史
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 用户输入
if prompt := st.chat_input("向 Agent 提问（支持中文、追问、看图、联网）",
                            disabled=st.session_state.chat_disabled):
    # 用户消息
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Agent 回复
    with st.chat_message("assistant"):
        with st.spinner("Agent 思考中..."):
            from dashboard.utils.api import chat
            history = [
                {"role": m["role"], "content": m["content"]}
                for m in st.session_state.messages[:-1]
            ]
            resp = chat(prompt, history=history)
            reply = resp.get("reply", "[无回复]")
            st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})

# 侧边栏：快捷提示
with st.sidebar:
    st.markdown("### 💡 试试这些问题")
    examples = [
        "请介绍下你自己",
        "商汤科技最近有什么新闻？",
        "帮我分析最近的告警事件",
        "什么是边缘计算？",
        "SenseNova 6.7 有什么特点？",
    ]
    for ex in examples:
        if st.button(ex, key=f"ex_{ex}"):
            # 直接插入并触发
            st.session_state.messages.append({"role": "user", "content": ex})
            st.rerun()
