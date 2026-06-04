"""联网搜索工具（基于 Tavily）。

Tavily 是专为 LLM 设计的搜索 API，返回 cleaned snippet（比 SerpAPI 干净）。
免费版 1000 次/月，足够课程演示。

使用：
    from cloud.agent.tools.tavily_search import search_web
    result = search_web("商汤科技最新动态", max_results=5)
"""

from __future__ import annotations

import json
import os
from typing import Optional


def search_web(query: str, max_results: int = 5,
               api_key: Optional[str] = None) -> str:
    """联网搜索并返回 cleaned 结果。

    参数：
        query: 搜索关键词
        max_results: 最大返回条数
        api_key: Tavily API Key（默认从 env 读）

    返回：
        格式化的搜索结果字符串（适合喂给 LLM）
    """
    api_key = api_key or os.environ.get("TAVILY_API_KEY", "")
    if not api_key:
        return "[错误] TAVILY_API_KEY 未设置，无法联网搜索"

    try:
        from tavily import TavilyClient
    except ImportError:
        return "[错误] 请先 pip install tavily-python"

    try:
        client = TavilyClient(api_key=api_key)
        # search_depth="basic" 更快，"advanced" 更准
        response = client.search(
            query=query,
            max_results=max_results,
            search_depth="basic",
            include_answer=True,  # 让 Tavily 生成一个汇总答案
        )
    except Exception as e:
        return f"[搜索失败] {type(e).__name__}: {e}"

    # 格式化输出
    parts = []
    if "answer" in response and response["answer"]:
        parts.append(f"【AI 汇总】{response['answer']}\n")

    for i, item in enumerate(response.get("results", []), 1):
        title = item.get("title", "")
        content = item.get("content", "")[:300]  # 截断
        url = item.get("url", "")
        parts.append(f"[{i}] {title}\n    URL: {url}\n    {content}\n")

    return "\n".join(parts) if parts else "[无搜索结果]"


# --------------------- OpenAI function calling schema ---------------------

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "tavily_search",
        "description": "联网搜索实时信息（新闻、人物、事件等）。当用户问题需要最新数据时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词，简洁明确"
                },
                "max_results": {
                    "type": "integer",
                    "description": "返回结果数量，默认 5",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 10,
                }
            },
            "required": ["query"]
        }
    }
}
