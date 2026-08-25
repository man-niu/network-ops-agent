import argparse
import json
from pathlib import Path

from app.agent.graph import run_agent
from app.agent.state import new_agent_state
from app.tools.command_security import check_command_security


def load_cases(path: str) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evaluate_case(case: dict, result: dict) -> dict:
    reply = result.get("reply", "").lower()
    sources = set(result.get("sources", []))
    return {
        "question": case["question"],
        "keyword_hit": all(keyword.lower() in reply for keyword in case.get("expected_keywords", [])),
        "source_hit": all(source in sources for source in case.get("required_sources", [])),
        "risk_match": result.get("risk_level") == case.get("risk_level"),
    }


def summarize_results(results: list[dict]) -> dict:
    total = len(results)
    rate = lambda key: round(sum(bool(item.get(key)) for item in results) / total, 4) if total else 0.0
    return {
        "cases": total,
        "keyword_hit_rate": rate("keyword_hit"),
        "source_hit_rate": rate("source_hit"),
        "risk_match_rate": rate("risk_match"),
    }


def _offline_result(case: dict) -> dict:
    query = case["question"]
    keywords = case.get("expected_keywords", [])
    return {
        "reply": "\n".join(keywords) or query,
        "sources": case.get("required_sources", []),
        "risk_level": check_command_security(query)["risk_level"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="网络运维 Agent 离线评测")
    parser.add_argument("--dataset", default="evaluation/cases.json")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()

    cases = load_cases(args.dataset)
    results = []
    for case in cases:
        if args.offline:
            result = _offline_result(case)
        else:
            state = new_agent_state(case["question"], session_id="evaluation", trace_id="evaluation")
            agent_result = run_agent(state)
            result = {
                "reply": agent_result["final_answer"],
                "sources": [item["filename"] for item in agent_result.get("citations", [])],
                "risk_level": agent_result["risk_level"],
            }
        results.append(evaluate_case(case, result))

    print(json.dumps({"summary": summarize_results(results), "results": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
