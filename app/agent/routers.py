from app.agent.state import AgentState


def route_after_evidence(state: AgentState) -> str:
    if state["evidence_score"] < 0.25 and state["retry_count"] < 1:
        return "rewrite_query"
    if state["intent"] in {"command_lookup", "troubleshooting", "configuration_review"}:
        return "security_check"
    return "generate_answer"
