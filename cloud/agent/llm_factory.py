"""商汤 SenseNova LLM 工厂（云端 Agent 核心）。

设计要点：
- **一个模型统一处理文本+视觉**：sensenova-6.7-flash-lite 支持多模态
- **OpenAI 兼容协议**：用 openai SDK 直接调，无需 sensenova SDK
- **支持 function calling**：tools 字段声明，tool_choice="auto"
- **支持流式响应**：stream=True，SSE
- **失败重试**：tenacity 3 次指数退避

使用：
    from cloud.agent.llm_factory import get_llm, get_vision_messages

    # 1. 普通文本对话
    llm = get_llm()
    resp = llm.invoke("你好，介绍下你自己")

    # 2. 视觉问答（看图）
    msgs = get_vision_messages(
        user_text="图中的人在做什么？",
        image_b64="iVBORw0KGgo...",  # base64 JPEG/PNG
    )
    resp = llm.invoke(msgs)
"""

from __future__ import annotations

import base64
import os
from typing import Any, List, Optional, Union

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

# --------------------- 配置 ---------------------

DEFAULT_BASE_URL = "https://token.sensenova.cn/v1"
DEFAULT_MODEL = "sensenova-6.7-flash-lite"


def get_api_key() -> str:
    """读取 SENSENOVA_API_KEY 环境变量。"""
    key = os.environ.get("SENSENOVA_API_KEY", "")
    if not key:
        raise RuntimeError(
            "SENSENOVA_API_KEY 未设置！请在 .env 文件中填入，"
            "或在启动前 export SENSENOVA_API_KEY=sk-xxx"
        )
    return key


def get_base_url() -> str:
    return os.environ.get("SENSENOVA_BASE_URL", DEFAULT_BASE_URL)


def get_model() -> str:
    return os.environ.get("SENSENOVA_MODEL", DEFAULT_MODEL)


# --------------------- LLM 客户端 ---------------------

class SensenovaClient:
    """商汤 SenseNova 客户端（OpenAI 兼容协议封装）。"""

    def __init__(self, api_key: Optional[str] = None,
                 base_url: Optional[str] = None,
                 model: Optional[str] = None,
                 timeout: float = 60.0):
        self.api_key = api_key or get_api_key()
        self.base_url = base_url or get_base_url()
        self.model = model or get_model()
        self.timeout = timeout

        # OpenAI 客户端
        self._client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def chat(self, messages: List[dict], **kwargs) -> dict:
        """普通对话（带重试）。

        参数：
            messages: OpenAI 风格消息列表
            **kwargs: 透传给 chat.completions.create

        返回：
            OpenAI 风格的 response（已转 dict）

        注意：
            SenseNova 6.7 Flash-Lite 默认开启"思考"（reasoning_effort=medium），
            思考过程会消耗很多 token。本方法默认关闭（reasoning_effort="none"），
            让模型直接回答，更适合 RAG/工具调用等场景。

            遇到 429 RPM 限流时 tenacity 会自动指数退避重试 3 次。
        """
        # 合并默认参数
        params = {
            "model": self.model,
            "messages": messages,
            "temperature": kwargs.pop("temperature", 0.6),
            "max_tokens": kwargs.pop("max_tokens", 2048),
            # 关闭思考，节省 token
            "reasoning_effort": kwargs.pop("reasoning_effort", "none"),
            **kwargs,
        }
        try:
            resp = self._client.chat.completions.create(**params)
            return resp.model_dump()
        except Exception as e:
            err_str = str(e)
            # 429 RPM 限流：友好提示（不暴露完整 stack）
            if "429" in err_str or "rpm" in err_str.lower() or "quota" in err_str.lower():
                print(f"[LLM] ⚠️  RPM 限流 (SenseNova 配额)，将自动重试...")
            raise  # 让 tenacity 接管重试

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def chat_stream(self, messages: List[dict], **kwargs):
        """流式对话（SSE）。"""
        params = {
            "model": self.model,
            "messages": messages,
            "temperature": kwargs.pop("temperature", 0.6),
            "max_tokens": kwargs.pop("max_tokens", 4096),
            "stream": True,
            "stream_options": {"include_usage": True},
            **kwargs,
        }
        stream = self._client.chat.completions.create(**params)
        for chunk in stream:
            yield chunk

    def vision_chat(self, user_text: str, image_b64: str,
                    system_prompt: Optional[str] = None,
                    **kwargs) -> str:
        """视觉问答（看图 + 回答）。

        参数：
            user_text: 用户的文本问题
            image_b64: base64 编码的图像（JPEG/PNG）
            system_prompt: 系统提示词（可选）

        返回：
            模型输出的文本
        """
        # 构造 image_url
        # 优先用 data URI 方式（避免上传）
        # SenseNova 接受 data:image/jpeg;base64,{b64}
        data_uri = f"data:image/jpeg;base64,{image_b64}"
        # 注意：base64 可能已经包含 data URI 前缀
        if not image_b64.startswith("data:"):
            data_uri = f"data:image/jpeg;base64,{image_b64}"
        else:
            data_uri = image_b64

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        messages.append({
            "role": "user",
            "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ],
        })

        resp_dict = self.chat(messages, **kwargs)
        return resp_dict["choices"][0]["message"]["content"]


# --------------------- 便捷函数 ---------------------

_singleton: Optional[SensenovaClient] = None


def get_llm() -> SensenovaClient:
    """获取全局 LLM 单例。"""
    global _singleton
    if _singleton is None:
        _singleton = SensenovaClient()
    return _singleton


def reset_singleton():
    """重置单例（测试用）。"""
    global _singleton
    _singleton = None


def get_vision_messages(user_text: str, image_b64: str,
                         system_prompt: Optional[str] = None) -> List[dict]:
    """构造视觉问答消息列表（OpenAI 格式）。"""
    data_uri = image_b64 if image_b64.startswith("data:") else f"data:image/jpeg;base64,{image_b64}"
    msgs = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    msgs.append({
        "role": "user",
        "content": [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": data_uri}},
        ],
    })
    return msgs
