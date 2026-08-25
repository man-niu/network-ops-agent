from fastapi.testclient import TestClient

import app.main as main_module


client = TestClient(main_module.app)


def test_empty_chat_is_rejected():
    response = client.post("/api/chat", json={"messages": []})
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "invalid_request"
    assert body["error"]["trace_id"]


def test_unknown_model_is_rejected():
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "查看 VLAN"}], "model": "unknown"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_model"


def test_runtime_info_excludes_api_keys():
    response = client.get("/api/runtime")
    assert response.status_code == 200
    body = response.json()
    assert body["llm"]["default_model"]
    assert body["llm"]["chat_endpoint"].endswith("/v1/chat/completions")
    assert body["embedding"]["model"]
    assert "api_key" not in body["llm"]


def test_health_reports_process_status():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_chat_returns_agent_metadata(monkeypatch):
    def fake_run_agent(state, **_):
        return {
            **state,
            "final_answer": "display vlan",
            "vendor": "huawei",
            "intent": "command_lookup",
            "risk_level": "low",
            "evidence_score": 0.9,
            "citations": [{"filename": "vrp-basics.md"}],
            "steps": [{"name": "retrieve_knowledge", "status": "completed"}],
        }

    monkeypatch.setattr(main_module, "run_agent", fake_run_agent)
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "华为查看 VLAN"}]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["trace_id"].startswith("trace-")
    assert body["sources"] == ["vrp-basics.md"]
    assert body["evidence_score"] == 0.9
