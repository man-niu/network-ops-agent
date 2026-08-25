import re
from typing import Any

from app.agent.prompts import INTENT_PROMPT, REWRITE_PROMPT, VENDOR_PROMPT
from app.agent.state import AgentState
from app.tools.citations import build_citations
from app.tools.command_security import check_command_security
from app.tools.device_capability import lookup_device_capability
from app.tools.knowledge_search import search_knowledge
from app.tools.ocr import run_ocr


def _invoke(llm: Any, prompt: str, fallback: str) -> str:
    if llm is None:
        return fallback
    try:
        result = llm.invoke(prompt) if hasattr(llm, "invoke") else llm(prompt)
        if hasattr(result, "content"):
            result = result.content
        if isinstance(result, dict):
            result = result.get("content") or result.get("text") or ""
        return str(result).strip() or fallback
    except Exception:
        return fallback


def _step(state: AgentState, name: str, status: str = "completed", **fields) -> dict:
    event = {"name": name, "status": status}
    event.update(fields)
    return {"steps": [*state.get("steps", []), event]}


def preprocess_node(state: AgentState) -> dict:
    return {"user_query": state["user_query"].strip(), **_step(state, "preprocess")}


def classify_intent_node(state: AgentState, llm: Any = None) -> dict:
    query = state["user_query"].lower()
    fallback = "troubleshooting" if any(word in query for word in ("故障", "异常", "不通", "告警")) else (
        "configuration_review" if any(word in query for word in ("风险", "审核", "检查配置")) else (
            "command_lookup" if any(word in query for word in ("命令", "配置", "查看", "如何")) else "general_qa"
        )
    )
    if fallback != "general_qa":
        return {"intent": fallback, **_step(state, "classify_intent", source="rule")}
    intent = _invoke(llm, INTENT_PROMPT.format(query=state["user_query"]), fallback).lower()
    valid = {"command_lookup", "troubleshooting", "configuration_review", "general_qa"}
    return {"intent": intent if intent in valid else fallback, **_step(state, "classify_intent", source="model")}


def detect_vendor_node(state: AgentState, llm: Any = None) -> dict:
    query = state["user_query"].lower()
    aliases = {
        "cisco": ("cisco", "ios", "ios-xe"),
        "huawei": ("华为", "huawei", "vrp"),
        "h3c": ("h3c", "comware"),
        "juniper": ("juniper", "junos"),
        "ruijie": ("锐捷", "ruijie", "rgos"),
    }
    fallback = next((vendor for vendor, words in aliases.items() if any(word in query for word in words)), None)
    if fallback:
        platform = next(
            (name for name in ("vrp", "ios-xe", "ios", "comware", "junos", "rgos") if name in query),
            None,
        )
        return {
            "vendor": fallback,
            "platform": platform,
            **_step(state, "detect_vendor", source="rule"),
        }
    vendor = _invoke(llm, VENDOR_PROMPT.format(query=state["user_query"]), fallback or "unknown").lower()
    if vendor not in aliases:
        vendor = fallback
    platform = next(
        (name for name in ("vrp", "ios-xe", "ios", "comware", "junos", "rgos") if name in query),
        None,
    )
    return {
        "vendor": vendor,
        "platform": platform,
        **_step(state, "detect_vendor", source="model"),
    }


def ocr_node(state: AgentState) -> dict:
    if not state.get("image_base64"):
        return _step(state, "ocr", status="skipped")
    result = run_ocr(state["image_base64"])
    if result["ok"]:
        return {"ocr_text": result["text"], **_step(state, "ocr")}
    return {
        "errors": [*state.get("errors", []), result["error"]],
        "fallbacks": [*state.get("fallbacks", []), {"from": "ocr", "to": "text_only", "reason": result["error"]}],
        **_step(state, "ocr", status="fallback"),
    }


def retrieve_knowledge_node(state: AgentState, retriever: Any = None) -> dict:
    query = state.get("rewritten_query") or state["user_query"]
    if state.get("ocr_text"):
        query = f"{query}\n{state['ocr_text'][:500]}"
    docs = search_knowledge(
        query,
        vendor=state.get("vendor"),
        platform=state.get("platform"),
        retriever=retriever,
    )
    return {"retrieved_docs": docs, **_step(state, "retrieve_knowledge", count=len(docs))}


def evaluate_evidence_node(state: AgentState) -> dict:
    docs = state.get("retrieved_docs", [])
    scores = [float(doc.get("score", 0.0)) for doc in docs if doc.get("score") is not None]
    evidence_score = max(scores, default=0.0)
    return {"evidence_score": round(min(max(evidence_score, 0.0), 1.0), 4), **_step(state, "evaluate_evidence")}


def rewrite_query_node(state: AgentState, llm: Any = None) -> dict:
    query = _invoke(
        llm,
        REWRITE_PROMPT.format(query=state["user_query"]),
        f"{state.get('vendor') or ''} {state['user_query']} 网络设备命令",
    )
    return {
        "rewritten_query": query,
        "retry_count": state.get("retry_count", 0) + 1,
        **_step(state, "rewrite_query"),
    }


def security_check_node(state: AgentState) -> dict:
    text = f"{state['user_query']}\n{state.get('ocr_text', '')}"
    security = check_command_security(text)
    capability = lookup_device_capability(state.get("vendor"), state.get("platform"), state["user_query"])
    return {
        "risk_level": security["risk_level"],
        "tool_results": [*state.get("tool_results", []), {"name": "command_security_check", **security}, {
            "name": "device_capability_lookup",
            **capability,
        }],
        **_step(state, "security_check"),
    }


def _fallback_answer(state: AgentState) -> str:
    docs = state.get("retrieved_docs", [])
    if not docs:
        return "知识库中暂未找到足够依据。请补充设备厂商、平台版本、现象或相关命令输出后再继续排查。"
    lines = ["根据检索到的知识库内容，建议："]
    for document in docs[:3]:
        lines.append(f"\n{document.get('content', '').strip()}")
    return "\n".join(lines)


def generate_answer_node(state: AgentState, llm: Any = None) -> dict:
    answer = _fallback_answer(state)
    if llm is not None:
        context = "\n\n---\n".join(doc.get("content", "") for doc in state.get("retrieved_docs", [])[:5])
        ocr_text = state.get("ocr_text", "").strip()
        ocr_section = f"\n\n图片识别文字（OCR）：\n{ocr_text}" if ocr_text else ""
        prompt = f"问题：{state['user_query']}{ocr_section}\n知识库依据：\n{context}\n请给出带命令、引用和风险提示的简洁答案。"
        answer = _invoke(llm, prompt, answer)
    return {
        "final_answer": answer,
        "citations": build_citations(state.get("retrieved_docs", [])),
        **_step(state, "generate_answer"),
    }


def validate_answer_node(state: AgentState, llm: Any = None) -> dict:
    answer = state.get("final_answer", "").strip() or _fallback_answer(state)
    if state.get("risk_level") == "high" and "风险" not in answer:
        answer = f"风险提示：该回答涉及高风险命令，请人工确认后再执行。\n\n{answer}"
    if state.get("evidence_score", 0.0) < 0.25 and "知识库" not in answer:
        answer = f"知识库证据不足，以下内容仅供排查参考：\n\n{answer}"
    return {"final_answer": answer, **_step(state, "validate_answer")}
