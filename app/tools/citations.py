def build_citations(documents: list[dict]) -> list[dict]:
    citations = []
    seen = set()
    for document in documents:
        metadata = document.get("metadata") or {}
        key = metadata.get("document_id") or (
            metadata.get("filename"),
            metadata.get("chunk_index"),
        )
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            {
                "document_id": metadata.get("document_id"),
                "filename": metadata.get("filename", "未知来源"),
                "vendor": metadata.get("vendor", "unknown"),
                "score": document.get("score", document.get("distance")),
            }
        )
    return citations
