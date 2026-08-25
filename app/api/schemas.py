from typing import Any

from pydantic import BaseModel, Field


class AgentStep(BaseModel):
    name: str
    status: str = "completed"
    duration_ms: float | None = None
    count: int | None = None


class FallbackEvent(BaseModel):
    from_: str = Field(alias="from")
    to: str
    reason: str


class AgentChatResponse(BaseModel):
    reply: str
    sources: list[str] = Field(default_factory=list)
    model_used: str = ""
    trace_id: str = ""
    intent: str = ""
    vendor: str | None = None
    risk_level: str = "low"
    evidence_score: float = 0.0
    steps: list[dict[str, Any]] = Field(default_factory=list)
    fallbacks: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    code: str
    message: str
    trace_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
