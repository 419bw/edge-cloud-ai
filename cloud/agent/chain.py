"""云端 LLM Agent 主链。

设计选择：
- 不直接用 LangChain 的 AgentExecutor（其内部较复杂，对多模态支持一般）
- 改为**手动 function calling 循环**：
  1. 把告警（含 base64 裁剪图）发给 SenseNova
  2. 如果模型返回 tool_calls，循环执行工具直到模型给出最终答案
  3. 返回最终文本

这种"裸 OpenAI 协议 + 工具循环"对 SenseNova 这种 OpenAI 兼容 API 更可控。
"""

from __future__ import annotations

import json
import logging
import time
from typing import List, Optional

from .llm_factory import SensenovaClient, get_llm
from .tools import execute_tool, ALL_SCHEMAS

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """你是一个边云协同智能系统的"云端大脑"。你的职责是分析边端（摄像头）上传的告警事件，给出安全风险评估和建议处置方案。

## 你的能力
- **看图**：边端会上传告警图像（裁剪的目标区域 + 缩略图），你可以"看到"现场
- **联网搜索**：当需要最新信息（如新闻、人物、事件背景）时，调用 tavily_search
- **本地知识库**：从私有文档（PDF/Word）检索相关知识
- **下发指令**：可以向边端发送控制指令（如切换模型、暂停检测）

## 你的输出格式
分析报告应包含：
1. **事件概述**：发生了什么（基于图像 + 边端检测结果）
2. **行为分析**：目标在做什么？是否有异常？
3. **风险评估**：低/中/高（依据是什么）
4. **建议处置**：给运维/保安的建议
5. **置信度**：你对分析的确信程度

## 注意
- 用简洁专业的中文
- 如果图像模糊或信息不足，明确说明
- 不要编造数据，不确定就说不确定
"""


class EdgeCloudAgent:
    """云端智能体。"""

    def __init__(self, llm: Optional[SensenovaClient] = None,
                 max_iterations: int = 5):
        self.llm = llm or get_llm()
        self.max_iterations = max_iterations
        self.tools = ALL_SCHEMAS

    def analyze_alert(self, alert: dict) -> str:
        """分析一条边端告警。

        参数：
            alert: AlertEvent 字典（含 detections / crop_b64 / thumb_b64 / reason）

        返回：
            最终分析报告（markdown 格式）
        """
        # 构造消息
        messages = self._build_alert_messages(alert)
        return self._run_agent_loop(messages)

    def chat(self, user_text: str, history: Optional[List[dict]] = None) -> str:
        """普通对话（dashboard 聊天界面用）。"""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_text})
        return self._run_agent_loop(messages)

    # --------------------- 内部 ---------------------

    def _build_alert_messages(self, alert: dict) -> List[dict]:
        """把 AlertEvent 转成 LLM 消息。"""
        # 文本部分：告警元信息
        dets = alert.get("detections", [])
        det_lines = []
        for d in dets:
            det_lines.append(
                f"  - {d['cls']} (置信度 {d['conf']:.2f}, bbox={[round(v,1) for v in d['bbox']]})"
            )
        det_text = "\n".join(det_lines) if det_lines else "  (无)"

        # 中文时间
        import datetime
        ts_ms = alert.get("ts", 0)
        ts_str = datetime.datetime.fromtimestamp(ts_ms / 1000).strftime("%Y-%m-%d %H:%M:%S")

        user_text = f"""## 边端告警事件

**设备**: {alert.get('device_id', 'unknown')}
**时间**: {ts_str}
**触发原因**: {alert.get('reason', 'unknown')}
**检测到**:
{det_text}

**帧 ID**: {alert.get('frame_id', 0)}

请分析现场情况，给出风险评估和建议。如果需要最新信息可调用联网搜索工具。
"""

        # 多模态消息：text + image_url
        content: list = [{"type": "text", "text": user_text}]

        # 优先用裁剪图，更清晰
        crop_b64 = alert.get("crop_b64")
        if crop_b64:
            data_uri = crop_b64 if crop_b64.startswith("data:") else f"data:image/jpeg;base64,{crop_b64}"
            content.append({
                "type": "image_url",
                "image_url": {"url": data_uri},
            })
            content.append({
                "type": "text",
                "text": "↑ 上面是边端裁剪的目标区域图",
            })

        # 也发缩略图作为上下文
        thumb_b64 = alert.get("thumb_b64")
        if thumb_b64:
            data_uri = thumb_b64 if thumb_b64.startswith("data:") else f"data:image/jpeg;base64,{thumb_b64}"
            content.append({
                "type": "image_url",
                "image_url": {"url": data_uri},
            })
            content.append({
                "type": "text",
                "text": "↑ 上面是事件发生时的整帧缩略图",
            })

        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ]

    def _run_agent_loop(self, messages: List[dict]) -> str:
        """手动 function calling 循环。"""
        for iteration in range(self.max_iterations):
            logger.debug(f"[agent] iteration {iteration + 1}/{self.max_iterations}")

            try:
                resp_dict = self.llm.chat(
                    messages,
                    tools=self.tools,
                    tool_choice="auto",
                    temperature=0.3,
                    max_tokens=2048,
                )
            except Exception as e:
                logger.error(f"[agent] LLM 调用失败: {e}")
                return f"[Agent 错误] LLM 调用失败: {e}"

            choice = resp_dict["choices"][0]
            message = choice["message"]
            finish_reason = choice.get("finish_reason")

            # 把 assistant 消息加回去（保留 reasoning 等字段）
            messages.append(message)

            # 1. 模型选择调用工具
            if message.get("tool_calls") or finish_reason == "tool_calls":
                tool_calls = message.get("tool_calls", [])
                for tc in tool_calls:
                    tool_name = tc["function"]["name"]
                    try:
                        args = json.loads(tc["function"]["arguments"])
                    except Exception as e:
                        args = {}
                        logger.warning(f"[agent] 解析工具参数失败: {e}")

                    logger.info(f"[agent] 调用工具: {tool_name}({args})")
                    result = execute_tool(tool_name, args)
                    # 截断过长的结果
                    if len(result) > 4000:
                        result = result[:4000] + "\n... (已截断)"

                    # 工具结果回传
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": result,
                    })
                # 继续循环让模型基于工具结果回答
                continue

            # 2. 模型给出最终回答
            content = message.get("content")
            if content:
                return content
            # content 为空（可能 finish_reason="length" 且只有 reasoning）
            return f"[警告] 模型未返回文本，finish_reason={finish_reason}，usage={resp_dict.get('usage')}"

        return "[警告] Agent 达到最大迭代次数仍未完成"
