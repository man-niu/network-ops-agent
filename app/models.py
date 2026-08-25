from typing import Optional

from pydantic import BaseModel, Field, field_validator


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(default_factory=list)
    model: Optional[str] = None
    image_base64: Optional[str] = None
    session_id: str = ""

    @field_validator("messages")
    @classmethod
    def validate_messages(cls, messages: list[ChatMessage]) -> list[ChatMessage]:
        user_messages = [message for message in messages if message.role == "user" and message.content.strip()]
        if not user_messages:
            raise ValueError("请提供用户问题")
        if len(user_messages[-1].content) > 8000:
            raise ValueError("问题长度不能超过 8000 个字符")
        return messages


class ChatResponse(BaseModel):
    reply: str
    sources: list[str] = Field(default_factory=list)
    model_used: str = ""
    trace_id: str = ""
    intent: str = ""
    vendor: Optional[str] = None
    risk_level: str = "low"
    evidence_score: float = 0.0
    steps: list[dict] = Field(default_factory=list)
    fallbacks: list[dict] = Field(default_factory=list)
    citations: list[dict] = Field(default_factory=list)


class IngestRequest(BaseModel):
    file_path: Optional[str] = None
    vendor: Optional[str] = None


class IngestResponse(BaseModel):
    chunks_ingested: int = 0
    message: str = ""


class OCRRequest(BaseModel):
    image_base64: str


class OCRResponse(BaseModel):
    text: str = ""
