"""RAG 检索工具（基于 Chroma 向量库）。

工作流程：
1. 用户查询
2. Embedding 模型把 query 转向量
3. Chroma 检索 top-K 相似 chunks
4. 把 chunks 拼成 context 字符串返回

支持两种 embedding：
- OpenAI text-embedding-3-small（需 OPENAI_API_KEY）
- 本地 sentence-transformers/BAAI-bge-m3（无需 API）
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


# --------------------- 检索 ---------------------

def query_knowledge_base(query: str, top_k: int = 5,
                         persist_dir: Optional[str] = None) -> str:
    """从知识库检索相关文档片段。

    参数：
        query: 用户问题
        top_k: 检索 top-k 个相关 chunk
        persist_dir: Chroma 持久化目录

    返回：
        格式化的检索结果（带来源）
    """
    persist_dir = persist_dir or os.environ.get(
        "CHROMA_PERSIST_DIR",
        str(Path(__file__).resolve().parent.parent.parent / "data" / "chroma_db")
    )

    try:
        import chromadb
    except ImportError:
        return "[错误] 请先 pip install chromadb"

    if not Path(persist_dir).exists():
        return f"[提示] 知识库尚未构建（{persist_dir} 不存在），请先运行 RAG 摄入脚本。"

    try:
        client = chromadb.PersistentClient(path=persist_dir)
        collection = client.get_or_create_collection(
            name="edge_cloud_kb",
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as e:
        return f"[Chroma 初始化失败] {type(e).__name__}: {e}"

    # Embedding
    query_embedding = _embed_query(query)
    if query_embedding is None:
        return "[错误] Embedding 失败"

    # 检索
    try:
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
        )
    except Exception as e:
        return f"[检索失败] {type(e).__name__}: {e}"

    if not results or not results.get("documents"):
        return "[无相关结果] 知识库中未找到与该问题相关的内容。"

    # 格式化
    parts = []
    for i, (doc, meta) in enumerate(zip(results["documents"][0], results["metadatas"][0]), 1):
        source = meta.get("source", "未知来源")
        parts.append(f"[文档 {i}] 来源: {source}\n{doc[:500]}\n")

    return "\n".join(parts)


# --------------------- Embedding ---------------------

def _embed_query(query: str) -> Optional[list[float]]:
    """对查询文本做 embedding。

    优先 OpenAI（如果设置了 OPENAI_API_KEY），否则用本地 sentence-transformers。
    """
    if os.environ.get("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client = OpenAI()
            resp = client.embeddings.create(
                model="text-embedding-3-small",
                input=query,
            )
            return resp.data[0].embedding
        except Exception as e:
            print(f"[RAG] OpenAI embedding 失败: {e}，尝试本地")

    # 本地 embedding
    try:
        from sentence_transformers import SentenceTransformer
        if not hasattr(_embed_query, "_model"):
            _embed_query._model = SentenceTransformer("BAAI/bge-small-zh-v1.5")
        return _embed_query._model.encode(query).tolist()
    except ImportError:
        print("[RAG] 请 pip install sentence-transformers")
        return None
    except Exception as e:
        print(f"[RAG] 本地 embedding 失败: {e}")
        return None


# --------------------- Function calling schema ---------------------

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "query_knowledge_base",
        "description": "从本地知识库（PDF/Word 文档）检索相关信息。基于 RAG 技术，适合回答私有领域问题。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "检索关键词或问题"
                },
                "top_k": {
                    "type": "integer",
                    "description": "返回 top-k 片段，默认 5",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 20,
                }
            },
            "required": ["query"]
        }
    }
}
