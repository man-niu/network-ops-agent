import re


VENDOR_ALIASES = {
    "cisco": {"cisco", "ios", "ios-xe", "nx-os"},
    "huawei": {"huawei", "vrp"},
    "h3c": {"h3c", "comware"},
    "juniper": {"juniper", "junos"},
    "ruijie": {"ruijie", "rgos"},
}


def _tokens(text: str) -> set[str]:
    return {
        token.lower()
        for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9_./-]*|[\u4e00-\u9fff]", text or "")
    }


def _vendor_matches(query: str, vendor: str) -> bool:
    vendor = (vendor or "").lower()
    query_tokens = _tokens(query)
    return bool(query_tokens.intersection(VENDOR_ALIASES.get(vendor, {vendor})))


def score_document(
    query: str,
    content: str,
    metadata: dict,
    distance: float | None = None,
) -> float:
    query_tokens = _tokens(query)
    content_tokens = _tokens(content)
    overlap = len(query_tokens & content_tokens) / max(len(query_tokens), 1)
    semantic = 1.0 - min(max(float(distance or 0.0), 0.0), 1.0)
    vendor = (metadata.get("vendor") or "").lower()
    vendor_bonus = 0.18 if vendor and _vendor_matches(query, vendor) else 0.0
    vendor_penalty = 0.18 if vendor and any(
        alias in query_tokens for aliases in VENDOR_ALIASES.values() for alias in aliases
    ) and not _vendor_matches(query, vendor) else 0.0
    command_bonus = 0.12 if any(
        token in content_tokens for token in query_tokens if len(token) > 2
    ) else 0.0
    score = 0.45 * semantic + 0.25 * overlap + vendor_bonus + command_bonus - vendor_penalty
    return round(min(max(score, 0.0), 1.0), 6)
