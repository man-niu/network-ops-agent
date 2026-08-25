from typing import Any, TypedDict


class AgentState(TypedDict):
    session_id: str
    user_query: str
    vendor: str | None
    platform: str | None
    intent: str
    image_base64: str | None
    ocr_text: str
    rewritten_query: str
    retrieved_docs: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    evidence_score: float
    risk_level: str
    citations: list[dict[str, Any]]
    final_answer: str
    trace_id: str
    retry_count: int
    errors: list[str]
    steps: list[dict[str, Any]]
    fallbacks: list[dict[str, Any]]


def new_agent_state(
    user_query: str,
    *,
    session_id: str = "",
    image_base64: str | None = None,
    trace_id: str = "",
) -> AgentState:
    return {
        "session_id": session_id,
        "user_query": user_query.strip(),
        "vendor": None,
        "platform": None,
        "intent": "",
        "image_base64": image_base64,
        "ocr_text": "",
        "rewritten_query": "",
        "retrieved_docs": [],
        "tool_results": [],
        "evidence_score": 0.0,
        "risk_level": "low",
        "citations": [],
        "final_answer": "",
        "trace_id": trace_id,
        "retry_count": 0,
        "errors": [],
        "steps": [],
        "fallbacks": [],
    }
