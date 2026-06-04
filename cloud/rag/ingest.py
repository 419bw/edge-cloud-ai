"""RAG 文档摄入脚本：把 PDF/Word 文件切片 → embedding → 存 Chroma。

用法：
    python -m cloud.rag.ingest --input cloud/data/docs/
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter


DEFAULT_DOCS_DIR = str(
    Path(__file__).resolve().parent.parent / "data" / "docs"
)
DEFAULT_PERSIST_DIR = str(
    Path(__file__).resolve().parent.parent / "data" / "chroma_db"
)
COLLECTION_NAME = "edge_cloud_kb"


def load_documents(input_dir: str) -> list[tuple[str, str]]:
    """加载目录下所有 PDF/Word/Txt 文件。

    返回: [(source_name, text_content), ...]
    """
    docs = []
    input_path = Path(input_dir)
    if not input_path.exists():
        print(f"[ingest] 目录不存在: {input_dir}")
        return docs

    for f in input_path.rglob("*"):
        if f.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(str(f))
                text = "\n".join(p.extract_text() or "" for p in reader.pages)
                docs.append((str(f), text))
                print(f"  [PDF]  {f.name}: {len(text)} chars")
            except Exception as e:
                print(f"  [PDF]  失败 {f.name}: {e}")
        elif f.suffix.lower() in (".docx", ".doc"):
            try:
                import docx2txt
                text = docx2txt.process(str(f))
                docs.append((str(f), text))
                print(f"  [DOCX] {f.name}: {len(text)} chars")
            except Exception as e:
                print(f"  [DOCX] 失败 {f.name}: {e}")
        elif f.suffix.lower() == ".txt":
            try:
                text = f.read_text(encoding="utf-8")
                docs.append((str(f), text))
                print(f"  [TXT]  {f.name}: {len(text)} chars")
            except Exception as e:
                print(f"  [TXT]  失败 {f.name}: {e}")
        elif f.suffix.lower() == ".md":
            try:
                text = f.read_text(encoding="utf-8")
                docs.append((str(f), text))
                print(f"  [MD]   {f.name}: {len(text)} chars")
            except Exception as e:
                print(f"  [MD]   失败 {f.name}: {e}")

    return docs


def split_documents(docs: list[tuple[str, str]],
                    chunk_size: int = 500, chunk_overlap: int = 80) -> list[dict]:
    """把文档切成 chunks。

    返回: [{"text": "...", "source": "..."}, ...]
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", "。", "，", " ", ""],
    )
    chunks = []
    for source, text in docs:
        if not text.strip():
            continue
        for s in splitter.split_text(text):
            chunks.append({"text": s, "source": source})
    return chunks


def get_embeddings(texts: list[str]) -> list[list[float]]:
    """获取文本 embeddings。

    优先 OpenAI（如果设置了 OPENAI_API_KEY），否则用本地 sentence-transformers。
    """
    if os.environ.get("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client = OpenAI()
            # OpenAI 一次最多 2048 个输入，分批
            all_emb = []
            batch_size = 100
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i+batch_size]
                resp = client.embeddings.create(
                    model="text-embedding-3-small",
                    input=batch,
                )
                all_emb.extend([d.embedding for d in resp.data])
            return all_emb
        except Exception as e:
            print(f"[ingest] OpenAI embedding 失败: {e}，尝试本地")

    # 本地 fallback
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np
        model = SentenceTransformer("BAAI/bge-small-zh-v1.5")
        emb = model.encode(texts, show_progress_bar=True)
        return emb.tolist()
    except ImportError:
        print("[ingest] 请 pip install sentence-transformers 或设置 OPENAI_API_KEY")
        return []


def ingest(input_dir: str, persist_dir: str = DEFAULT_PERSIST_DIR,
           collection_name: str = COLLECTION_NAME, reset: bool = False):
    """执行完整摄入流程。"""
    print(f"[ingest] 输入目录: {input_dir}")
    print(f"[ingest] 持久化目录: {persist_dir}")

    Path(persist_dir).mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=persist_dir)

    if reset:
        try:
            client.delete_collection(collection_name)
            print(f"[ingest] 已删除旧 collection: {collection_name}")
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    # 1. 加载
    print("\n[ingest] Step 1/3: 加载文档")
    docs = load_documents(input_dir)
    if not docs:
        print("[ingest] 没有找到任何文档")
        return
    print(f"  共 {len(docs)} 个文档")

    # 2. 切片
    print("\n[ingest] Step 2/3: 文本切片")
    chunks = split_documents(docs)
    print(f"  共 {len(chunks)} 个 chunks")

    if not chunks:
        print("[ingest] 没有可用的 chunks")
        return

    # 3. Embedding + 存 Chroma
    print("\n[ingest] Step 3/3: Embedding + 存储")
    texts = [c["text"] for c in chunks]
    sources = [c["source"] for c in chunks]
    ids = [f"chunk_{i}" for i in range(len(chunks))]

    embeddings = get_embeddings(texts)
    if not embeddings or len(embeddings) != len(texts):
        print(f"[ingest] Embedding 数量不匹配: {len(embeddings)} vs {len(texts)}")
        return

    # 批量写入（Chroma 限制）
    batch_size = 500
    for i in range(0, len(chunks), batch_size):
        end = min(i + batch_size, len(chunks))
        collection.add(
            ids=ids[i:end],
            documents=texts[i:end],
            metadatas=[{"source": s} for s in sources[i:end]],
            embeddings=embeddings[i:end],
        )
        print(f"  已写入 {end}/{len(chunks)} chunks")

    print(f"\n[ingest] ✓ 完成！共 {collection.count()} 个 chunks 存入 {collection_name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RAG 文档摄入")
    parser.add_argument("--input", "-i", default=DEFAULT_DOCS_DIR, help="输入文档目录")
    parser.add_argument("--persist", "-p", default=DEFAULT_PERSIST_DIR, help="Chroma 持久化目录")
    parser.add_argument("--reset", action="store_true", help="清空旧数据")
    args = parser.parse_args()
    ingest(args.input, args.persist, reset=args.reset)
