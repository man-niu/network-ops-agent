from typing import Any

from app.rag_engine import retrieve


def search_knowledge(
    query: str,
    *,
    vendor: str | None = None,
    platform: str | None = None,
    top_k: int = 5,
    retriever: Any | None = None,
) -> list[dict]:
    if retriever is None:
        return retrieve(query, top_k=top_k, vendor=vendor, platform=platform)
    if hasattr(retriever, "search"):
        return retriever.search(query, vendor=vendor, platform=platform, top_k=top_k)
    return retriever(query, vendor=vendor, platform=platform, top_k=top_k)
