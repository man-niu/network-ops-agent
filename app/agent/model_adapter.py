"""Adapter that exposes the existing HTTP model gateway as a LangGraph node dependency."""

from app.rag_engine import chat_with_model


class NetworkOpsLLM:
    def __init__(self, model: str):
        self.model = model

    def invoke(self, prompt: str) -> str:
        reply = chat_with_model(
            [
                {
                    "role": "system",
                    "content": "你是网络运维 Agent 的内部推理组件。严格按用户要求的格式回答，不要解释你的角色。",
                },
                {"role": "user", "content": prompt},
            ],
            model=self.model,
        )
        if reply.startswith("[") and ("错误" in reply or "失败" in reply):
            raise RuntimeError(reply)
        return reply
