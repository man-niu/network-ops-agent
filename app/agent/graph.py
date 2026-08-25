from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    classify_intent_node,
    detect_vendor_node,
    evaluate_evidence_node,
    generate_answer_node,
    ocr_node,
    preprocess_node,
    retrieve_knowledge_node,
    rewrite_query_node,
    security_check_node,
    validate_answer_node,
)
from app.agent.routers import route_after_evidence
from app.agent.state import AgentState


class _DefaultRetriever:
    def search(self, query: str, *, vendor=None, platform=None, top_k=5):
        from app.rag_engine import retrieve

        return retrieve(query, top_k=top_k, vendor=vendor, platform=platform)


def build_agent_graph(llm: Any | None = None, retriever: Any | None = None):
    retriever = retriever or _DefaultRetriever()
    graph = StateGraph(AgentState)
    graph.add_node("preprocess", preprocess_node)
    graph.add_node("classify_intent", lambda state: classify_intent_node(state, llm))
    graph.add_node("detect_vendor", lambda state: detect_vendor_node(state, llm))
    graph.add_node("ocr", ocr_node)
    graph.add_node("retrieve_knowledge", lambda state: retrieve_knowledge_node(state, retriever))
    graph.add_node("evaluate_evidence", evaluate_evidence_node)
    graph.add_node("rewrite_query", lambda state: rewrite_query_node(state, llm))
    graph.add_node("security_check", security_check_node)
    graph.add_node("generate_answer", lambda state: generate_answer_node(state, llm))
    graph.add_node("validate_answer", lambda state: validate_answer_node(state, llm))

    graph.add_edge(START, "preprocess")
    graph.add_edge("preprocess", "classify_intent")
    graph.add_edge("classify_intent", "detect_vendor")
    graph.add_edge("detect_vendor", "ocr")
    graph.add_edge("ocr", "retrieve_knowledge")
    graph.add_edge("retrieve_knowledge", "evaluate_evidence")
    graph.add_conditional_edges(
        "evaluate_evidence",
        route_after_evidence,
        {
            "rewrite_query": "rewrite_query",
            "security_check": "security_check",
            "generate_answer": "generate_answer",
        },
    )
    graph.add_edge("rewrite_query", "retrieve_knowledge")
    graph.add_edge("security_check", "generate_answer")
    graph.add_edge("generate_answer", "validate_answer")
    graph.add_edge("validate_answer", END)
    return graph.compile()


def run_agent(
    state: AgentState,
    *,
    config: dict | None = None,
    llm: Any | None = None,
    retriever: Any | None = None,
) -> AgentState:
    return build_agent_graph(llm=llm, retriever=retriever).invoke(state, config=config)
