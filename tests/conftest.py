from pathlib import Path

import pytest


@pytest.fixture
def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


class FakeRetriever:
    def __init__(self):
        self.calls = 0

    def search(self, query: str, *, vendor=None, platform=None, top_k=5):
        self.calls += 1
        score = 0.1 if self.calls == 1 else 0.8
        return [
            {
                "content": "display vlan",
                "score": score,
                "metadata": {
                    "document_id": "fake-doc",
                    "filename": "vrp-basics.md",
                    "vendor": "huawei",
                },
            }
        ]


class FakeLLM:
    def invoke(self, prompt: str):
        return "display vlan"


@pytest.fixture
def fake_retriever():
    return FakeRetriever()


@pytest.fixture
def fake_llm():
    return FakeLLM()
