from app.agent.graph import run_agent
from app.agent.state import new_agent_state


def test_agent_routes_to_second_retrieval_only_once(fake_retriever, fake_llm):
    state = new_agent_state(
        user_query="华为查看 VLAN",
        session_id="s1",
        trace_id="t1",
    )
    result = run_agent(state, retriever=fake_retriever, llm=fake_llm)
    assert result["final_answer"]
    assert result["retry_count"] <= 1
    assert fake_retriever.calls <= 2


def test_rule_detection_keeps_huawei_vendor_when_model_is_unstructured(fake_retriever, fake_llm):
    state = new_agent_state("华为交换机如何查看 VLAN", trace_id="t2")
    result = run_agent(state, retriever=fake_retriever, llm=fake_llm)
    assert result["vendor"] == "huawei"
    assert result["intent"] == "command_lookup"
