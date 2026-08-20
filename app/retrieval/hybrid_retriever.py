from collections.abc import Callable, Iterable

from app.config import RETRIEVAL_MIN_SCORE
from app.retrieval.metadata_filter import matches_metadata
from app.retrieval.reranker import score_document


class HybridRetriever:
    """Combine vector candidates with keyword scoring and metadata filters."""

    def __init__(
        self,
        *,
        vector_search: Callable[[str, int], list[dict]] | None = None,
        documents_provider: Callable[[], Iterable[dict]] | None = None,
        embedding: Callable[[str], list[float]] | None = None,
        vector_query: Callable[[list[float], int], dict] | None = None,
        min_score: float = RETRIEVAL_MIN_SCORE,
    ):
        self.vector_search = vector_search
        self.documents_provider = documents_provider
        self.embedding = embedding
        self.vector_query = vector_query
        self.min_score = min_score

    def search(
        self,
        query: str,
        *,
        vendor: str | None = None,
        platform: str | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        candidates: dict[str, dict] = {}
        if self.vector_search:
            for item in self.vector_search(query, max(top_k * 2, top_k)):
                key = item.get("metadata", {}).get("document_id") or item.get("content", "")
                candidates[key] = dict(item)

        if self.documents_provider:
            for item in self.documents_provider():
                key = item.get("metadata", {}).get("document_id") or item.get("content", "")
                candidates.setdefault(key, dict(item))

        scored = []
        for item in candidates.values():
            metadata = item.get("metadata") or {}
            if not matches_metadata(metadata, vendor=vendor, platform=platform):
                continue
            item["score"] = score_document(
                query,
                item.get("content", ""),
                metadata,
                item.get("distance"),
            )
            if item["score"] >= self.min_score:
                scored.append(item)

        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:top_k]
