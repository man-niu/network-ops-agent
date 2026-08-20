"""RAG 检索增强生成引擎 - 支持 ChromaDB 和内存两种模式"""
import os
import json
import logging
import hashlib
from pathlib import Path
from typing import List, Optional

import httpx

from app.config import (
    ONE_API_BASE, ONE_API_KEY,
    DEEPSEEK_API_KEY, DEEPSEEK_API_BASE,
    CHROMA_DB_PATH, CHROMA_COLLECTION,
    EMBEDDING_MODEL, EMBEDDING_API_BASE, EMBEDDING_API_KEY,
    TOP_K, SYSTEM_PROMPT, EMBEDDING_TIMEOUT_SECONDS, LLM_TIMEOUT_SECONDS,
)

logger = logging.getLogger(__name__)

# ── 向量存储抽象层：支持 ChromaDB 和内存两种模式 ──

class VectorStore:
    def add(self, ids, documents, metadatas, embeddings): raise NotImplementedError
    def upsert(self, ids, documents, metadatas, embeddings): raise NotImplementedError
    def query(self, query_embeddings, n_results): raise NotImplementedError
    def count(self): return 0
    def all_documents(self): return []

class MemoryVectorStore(VectorStore):
    """纯内存向量存储（无需安装 chromadb）"""
    def __init__(self):
        self._docs = []
    def add(self, ids, documents, metadatas, embeddings):
        for i in range(len(documents)):
            self._docs.append({
                "id": ids[i] if i < len(ids) else f"doc_{len(self._docs)}",
                "document": documents[i],
                "metadata": metadatas[i] if i < len(metadatas) else {},
                "embedding": embeddings[i] if i < len(embeddings) else [],
            })
    def upsert(self, ids, documents, metadatas, embeddings):
        indexed = {doc["id"]: index for index, doc in enumerate(self._docs)}
        for i, document in enumerate(documents):
            item = {
                "id": ids[i] if i < len(ids) else f"doc_{len(self._docs)}",
                "document": document,
                "metadata": metadatas[i] if i < len(metadatas) else {},
                "embedding": embeddings[i] if i < len(embeddings) else [],
            }
            existing = indexed.get(item["id"])
            if existing is None:
                indexed[item["id"]] = len(self._docs)
                self._docs.append(item)
            else:
                self._docs[existing] = item
    def query(self, query_embeddings, n_results=5):
        if not self._docs:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

        import math
        qe = query_embeddings[0]
        scored = []
        for d in self._docs:
            if not d["embedding"]:
                continue
            dot = sum(a*b for a,b in zip(qe, d["embedding"]))
            na = math.sqrt(sum(a*a for a in qe))
            nb = math.sqrt(sum(b*b for b in d["embedding"]))
            sim = dot / (na * nb + 1e-10)
            scored.append((1 - sim, d))

        scored.sort(key=lambda x: x[0])
        top = scored[:n_results]
        return {
            "ids": [[s[1]["id"] for s in top]],
            "documents": [[s[1]["document"] for s in top]],
            "metadatas": [[s[1]["metadata"] for s in top]],
            "distances": [[s[0] for s in top]],
        }
    def count(self):
        return len(self._docs)
    def all_documents(self):
        return [
            {
                "content": item["document"],
                "metadata": item["metadata"],
                "distance": None,
            }
            for item in self._docs
        ]
    def save(self, path):
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        data = [{"id": d["id"], "document": d["document"],
                  "metadata": d["metadata"], "embedding": d["embedding"]}
                for d in self._docs]
        (path / "vector_store.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8")
    def load(self, path):
        p = Path(path) / "vector_store.json"
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            self._docs = data
            logger.info(f"已从 {p} 恢复 {len(self._docs)} 条向量数据")


def _create_vector_store():
    """创建向量存储（优先 ChromaDB，回退内存模式）"""
    try:
        import chromadb
        client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
        try:
            collection = client.get_collection(CHROMA_COLLECTION)
            logger.info(f"ChromaDB OK: {CHROMA_COLLECTION}, {collection.count()} 条")
            return collection
        except Exception:
            collection = client.create_collection(CHROMA_COLLECTION)
            logger.info(f"已创建 ChromaDB 集合: {CHROMA_COLLECTION}")
            return collection
    except ImportError:
        logger.info("ChromaDB 未安装，使用内存向量存储")
        store = MemoryVectorStore()
        store.load(CHROMA_DB_PATH)
        return store
    except Exception as e:
        logger.warning(f"ChromaDB 初始化失败 ({e})，使用内存向量存储")
        store = MemoryVectorStore()
        store.load(CHROMA_DB_PATH)
        return store


_vector_store = None

def _get_store():
    global _vector_store
    if _vector_store is None:
        _vector_store = _create_vector_store()
    return _vector_store


# ── LLM 调用 ──

def _get_llm_base_url() -> str:
    if ONE_API_KEY:
        return ONE_API_BASE.rstrip("/")
    if DEEPSEEK_API_KEY:
        return DEEPSEEK_API_BASE.rstrip("/")
    return ONE_API_BASE.rstrip("/")

def _get_llm_api_key() -> str:
    if ONE_API_KEY:
        return ONE_API_KEY
    if DEEPSEEK_API_KEY:
        return DEEPSEEK_API_KEY
    return ""


def get_embedding(text: str) -> List[float]:
    if not EMBEDDING_API_KEY:
        logger.info("未配置 Embedding API Key，使用本地嵌入（_local_embedding）")
        return _local_embedding(text)
    try:
        url = f"{EMBEDDING_API_BASE.rstrip('/')}/v1/embeddings"
        headers = {
            "Authorization": f"Bearer {EMBEDDING_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {"model": EMBEDDING_MODEL, "input": text}
        with httpx.Client(timeout=EMBEDDING_TIMEOUT_SECONDS) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    except Exception as e:
        logger.warning(f"嵌入向量获取失败 ({e})，使用本地嵌入")
        return _local_embedding(text)


def _local_embedding(text: str) -> List[float]:
    """无依赖本地嵌入：CJK 单字+双字组 + ASCII 词哈希到 384 维（L2 归一化，带符号）。

    无 Embedding API 时的兜底方案，检索质量远优于逐字符哈希。
    """
    import re
    dim = 384
    vec = [0.0] * dim
    grams = set()
    for tok in re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]", text):
        if re.fullmatch(r"[\u4e00-\u9fff]", tok):
            grams.add(tok)
        else:
            grams.add(tok.lower())
    chars = [c for c in text if "\u4e00" <= c <= "\u9fff"]
    for i in range(len(chars) - 1):
        grams.add(chars[i] + chars[i + 1])
    for g in grams:
        h = hashlib.md5(g.encode("utf-8")).hexdigest()
        idx = int(h[:4], 16) % dim
        sign = 1.0 if int(h[4:8], 16) % 2 == 0 else -1.0
        vec[idx] += sign
    norm = sum(v * v for v in vec) ** 0.5
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def store_info() -> dict:
    """返回当前向量存储的状态信息"""
    store = _get_store()
    return {
        "store_type": type(store).__name__,
        "documents": store.count(),
        "path": CHROMA_DB_PATH,
    }


def _vector_retrieve(query: str, top_k: int = TOP_K) -> List[dict]:
    store = _get_store()
    if store.count() == 0:
        return []

    qe = get_embedding(query)
    results = store.query(query_embeddings=[qe], n_results=min(top_k, store.count()))

    docs = []
    if results.get("documents") and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i] if results.get("metadatas") and results["metadatas"][0] else {}
            dist = results["distances"][0][i] if results.get("distances") else 0
            docs.append({"content": doc, "metadata": meta, "distance": dist})
    return docs


def retrieve(query: str, top_k: int = TOP_K, vendor: Optional[str] = None, platform: Optional[str] = None) -> List[dict]:
    from app.retrieval.hybrid_retriever import HybridRetriever

    store = _get_store()
    provider = store.all_documents if isinstance(store, MemoryVectorStore) else None
    retriever = HybridRetriever(
        vector_search=_vector_retrieve,
        documents_provider=provider,
    )
    return retriever.search(query, vendor=vendor, platform=platform, top_k=top_k)


def add_documents(docs: List[dict]):
    store = _get_store()
    ids = []
    texts = []
    metadatas = []
    for doc in docs:
        metadata = dict(doc.get("metadata", {}))
        content = doc["content"]
        content_hash = metadata.get("content_hash") or hashlib.sha256(content.encode("utf-8")).hexdigest()
        document_id = metadata.get("document_id") or hashlib.sha256(
            f"{metadata.get('file_path', '')}:{metadata.get('chunk_index', 0)}:{content_hash}".encode("utf-8")
        ).hexdigest()[:32]
        metadata["content_hash"] = content_hash
        metadata["document_id"] = document_id
        ids.append(document_id)
        texts.append(content)
        metadatas.append(metadata)

    embeddings = [get_embedding(t) for t in texts]
    if hasattr(store, "upsert"):
        store.upsert(ids=ids, documents=texts, metadatas=metadatas, embeddings=embeddings)
    else:
        store.add(ids=ids, documents=texts, metadatas=metadatas, embeddings=embeddings)

    # 如果是内存模式，持久化到磁盘
    if isinstance(store, MemoryVectorStore):
        store.save(CHROMA_DB_PATH)
    logger.info(f"已添加 {len(docs)} 个文档片段（共 {store.count()} 条）")


def build_prompt(query: str, context_docs: List[dict], ocr_text: str = "") -> List[dict]:
    context_str = ""
    if context_docs:
        context_str = "\n\n---\n".join([
            f"[来源: {d['metadata'].get('vendor', '未知')} | {d['metadata'].get('filename', '未知')}]\n{d['content']}"
            for d in context_docs
        ])

    user_content = query
    if ocr_text:
        user_content = f"""[图片文字识别结果]
{ocr_text}

[用户问题]
{query}"""
    if context_str:
        user_content = f"""[知识库参考信息]
{context_str}

{user_content}"""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def chat_with_model(messages: List[dict], model: str = "deepseek-chat", image_base64: Optional[str] = None) -> str:
    base_url = _get_llm_base_url()
    api_key = _get_llm_api_key()
    url = f"{base_url}/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    VISION_MODELS = {"gpt-4o", "gpt-4o-mini", "claude-3.5-sonnet", "qwen-vl-max", "glm-4v", "deepseek-vl2"}
    # Direct DeepSeek official API does not support image_url multimodal messages.
    is_deepseek_official = "api.deepseek.com" in base_url
    can_send_vision_content = ONE_API_KEY and not is_deepseek_official

    if image_base64:
        if model not in VISION_MODELS or not can_send_vision_content:
            logger.info(f"Model {model} or channel does not support images, using OCR text only")
        else:
            for i in range(len(messages) - 1, -1, -1):
                if messages[i]["role"] == "user":
                    orig = messages[i]["content"]
                    messages[i]["content"] = [
                        {"type": "text", "text": orig},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_base64}"}}
                    ]
                    break

    payload = {"model": model, "messages": messages, "temperature": 0.3, "max_tokens": 4096}
    logger.info(f"LLM 调用: {base_url} | {model} | has_image={bool(image_base64)}")

    try:
        with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
    except httpx.ConnectError:
        if ONE_API_KEY and not DEEPSEEK_API_KEY:
            return ("[错误] 无法连接 One API（端口 3000），请确保已启动。\n\n"
                    "如需直连 DeepSeek，请在 .env 中配置 DEEPSEEK_API_KEY 并删除 ONE_API_KEY")
        return "[错误] 无法连接到大模型服务，请检查 API 地址和密钥是否正确"
    except Exception as e:
        logger.exception("LLM 调用失败")
        return f"[大模型调用失败: {e}]"


def query(question: str, model: str = "deepseek-chat", image_base64: Optional[str] = None) -> dict:
    ocr_text = ""
    if image_base64:
        from app.ocr_processor import ocr_image_from_base64
        ocr_text = ocr_image_from_base64(image_base64)
        logger.info(f"OCR 文本: {ocr_text[:200]}...")

    search = question
    if ocr_text and ocr_text.strip():
        search = f"{question}\n{ocr_text[:500]}"

    context_docs = retrieve(search)
    messages = build_prompt(question, context_docs, ocr_text)
    reply = chat_with_model(messages, model, image_base64)

    sources = list(set(
        d["metadata"].get("filename", "未知来源")
        for d in context_docs if d.get("metadata", {}).get("filename")
    ))
    return {"reply": reply, "sources": sources, "model_used": model}
