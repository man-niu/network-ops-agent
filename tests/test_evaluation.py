from evaluation.run import evaluate_case, summarize_results


def test_evaluate_case_checks_keywords_sources_and_risk():
    case = {
        "question": "华为查看 VLAN",
        "expected_keywords": ["display vlan"],
        "required_sources": ["vrp-basics.md"],
        "risk_level": "low",
    }
    result = evaluate_case(
        case,
        {"reply": "display vlan", "sources": ["vrp-basics.md"], "risk_level": "low"},
    )
    assert result["keyword_hit"] is True
    assert result["source_hit"] is True
    assert result["risk_match"] is True


def test_summary_calculates_rates():
    summary = summarize_results([{"keyword_hit": True, "source_hit": True, "risk_match": True}])
    assert summary["cases"] == 1
    assert summary["keyword_hit_rate"] == 1.0
