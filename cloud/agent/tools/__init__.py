"""Agent 工具集。

可用工具：
- tavily_search: 联网搜索（Tavily）
- rag_query: 本地知识库检索
- mqtt_publish: 向边端下发指令
"""

from .tavily_search import search_web, TOOL_SCHEMA as TAVILY_SCHEMA
from .rag_query import query_knowledge_base, TOOL_SCHEMA as RAG_SCHEMA
from .mqtt_publish import publish_command, TOOL_SCHEMA as MQTT_SCHEMA

ALL_SCHEMAS = [TAVILY_SCHEMA, RAG_SCHEMA, MQTT_SCHEMA]

ALL_TOOLS = {
    "tavily_search": search_web,
    "query_knowledge_base": query_knowledge_base,
    "publish_command": publish_command,
}


def execute_tool(name: str, arguments: dict) -> str:
    """根据工具名和参数执行工具。

    参数：
        name: 工具名（对应 TOOL_SCHEMA.function.name）
        arguments: 参数字典

    返回：
        工具执行结果字符串
    """
    func = ALL_TOOLS.get(name)
    if func is None:
        return f"[错误] 未知工具: {name}"
    try:
        return func(**arguments)
    except Exception as e:
        return f"[工具执行失败] {type(e).__name__}: {e}"
