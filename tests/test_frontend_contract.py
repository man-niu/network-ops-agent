from pathlib import Path


def test_frontend_contract_contains_agent_fields():
    script = Path("app/static/script.js").read_text(encoding="utf-8")
    html = Path("app/static/index.html").read_text(encoding="utf-8")
    assert "evidence_score" in script
    assert "risk_level" in script
    assert "trace_id" in script
    assert "agent-status" in html
