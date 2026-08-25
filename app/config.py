import os
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


for stream in (sys.stdout, sys.stderr):
    if stream is not None and hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env", override=True)
except ImportError:
    pass


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None else value.strip()


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    one_api_base: str = Field(default_factory=lambda: _env("ONE_API_BASE", "http://localhost:3000"))
    one_api_key: str = Field(default_factory=lambda: _env("ONE_API_KEY", ""))
    deepseek_api_key: str = Field(default_factory=lambda: _env("DEEPSEEK_API_KEY", ""))
    deepseek_api_base: str = Field(default_factory=lambda: _env("DEEPSEEK_API_BASE", "https://api.deepseek.com"))

    default_model: str = Field(default_factory=lambda: _env("DEFAULT_MODEL", "deepseek-chat"))
    available_models: str = Field(
        default_factory=lambda: _env(
            "AVAILABLE_MODELS",
            "deepseek-chat,deepseek-coder,gpt-4o,claude-3.5-sonnet,qwen-vl-max,glm-4v",
        )
    )

    chroma_db_path: str = Field(default_factory=lambda: _env("CHROMA_DB_PATH", str(APP_DIR / "chroma_db")))
    chroma_collection: str = Field(default_factory=lambda: _env("CHROMA_COLLECTION", "network_docs"))
    knowledge_base_path: str = Field(
        default_factory=lambda: _env("KNOWLEDGE_BASE_PATH", str(APP_DIR / "knowledge_base"))
    )

    embedding_model: str = Field(default_factory=lambda: _env("EMBEDDING_MODEL", "text-embedding-3-small"))
    embedding_api_base: str = Field(default_factory=lambda: _env("EMBEDDING_API_BASE", ""))
    embedding_api_key: str = Field(default_factory=lambda: _env("EMBEDDING_API_KEY", ""))

    chunk_size: int = Field(default_factory=lambda: int(_env("CHUNK_SIZE", "512")))
    chunk_overlap: int = Field(default_factory=lambda: int(_env("CHUNK_OVERLAP", "50")))
    top_k: int = Field(default_factory=lambda: int(_env("TOP_K", "5")))
    rerank_top_k: int = Field(default_factory=lambda: int(_env("RERANK_TOP_K", "3")))
    retrieval_min_score: float = Field(default_factory=lambda: float(_env("RETRIEVAL_MIN_SCORE", "0.25")))

    host: str = Field(default_factory=lambda: _env("HOST", "0.0.0.0"))
    port: int = Field(default_factory=lambda: int(_env("PORT", "8000")))
    enable_ocr: bool = Field(default_factory=lambda: _env("ENABLE_OCR", "true").lower() == "true")
    image_max_bytes: int = Field(default_factory=lambda: int(_env("IMAGE_MAX_BYTES", "10485760")))
    llm_timeout_seconds: float = Field(default_factory=lambda: float(_env("LLM_TIMEOUT_SECONDS", "120")))
    embedding_timeout_seconds: float = Field(default_factory=lambda: float(_env("EMBEDDING_TIMEOUT_SECONDS", "30")))
    max_agent_retries: int = Field(default_factory=lambda: int(_env("MAX_AGENT_RETRIES", "1")))

    @model_validator(mode="after")
    def validate_limits(self) -> "Settings":
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be between 0 and chunk_size - 1")
        if self.top_k <= 0 or self.rerank_top_k <= 0:
            raise ValueError("retrieval limits must be positive")
        if self.image_max_bytes <= 0:
            raise ValueError("image_max_bytes must be positive")
        if self.max_agent_retries < 0:
            raise ValueError("max_agent_retries must be non-negative")
        return self

    def allowed_models(self) -> list[str]:
        models = []
        for model in self.available_models.split(","):
            model = model.strip()
            if model and model not in models:
                models.append(model)
        return models

    def validate_model(self, model: str) -> str:
        normalized = (model or "").strip()
        if normalized not in self.allowed_models():
            raise ValueError(f"model is not available: {normalized or '<empty>'}")
        return normalized

    def resolved_embedding_api_base(self) -> str:
        return (self.embedding_api_base or self.one_api_base).rstrip("/")

    def resolved_embedding_api_key(self) -> str:
        return self.embedding_api_key or self.one_api_key

    def llm_provider(self) -> str:
        base = self.one_api_base if self.one_api_key else self.deepseek_api_base
        normalized = base.lower()
        if "siliconflow" in normalized:
            return "siliconflow"
        if "deepseek.com" in normalized:
            return "deepseek"
        if self.one_api_key:
            return "openai-compatible-gateway"
        return "none"

    def llm_base_url(self) -> str:
        return (self.one_api_base if self.one_api_key else self.deepseek_api_base).rstrip("/")

    def embedding_provider(self) -> str:
        if not self.resolved_embedding_api_key():
            return "local-fallback"
        base = self.resolved_embedding_api_base().lower()
        return "siliconflow" if "siliconflow" in base else "openai-compatible"


settings = Settings()

ONE_API_BASE = settings.one_api_base
ONE_API_KEY = settings.one_api_key
DEEPSEEK_API_KEY = settings.deepseek_api_key
DEEPSEEK_API_BASE = settings.deepseek_api_base
DEFAULT_MODEL = settings.default_model
AVAILABLE_MODELS = settings.allowed_models()
CHROMA_DB_PATH = settings.chroma_db_path
CHROMA_COLLECTION = settings.chroma_collection
KNOWLEDGE_BASE_PATH = settings.knowledge_base_path
EMBEDDING_MODEL = settings.embedding_model
EMBEDDING_API_BASE = settings.resolved_embedding_api_base()
EMBEDDING_API_KEY = settings.resolved_embedding_api_key()
CHUNK_SIZE = settings.chunk_size
CHUNK_OVERLAP = settings.chunk_overlap
TOP_K = settings.top_k
RERANK_TOP_K = settings.rerank_top_k
RETRIEVAL_MIN_SCORE = settings.retrieval_min_score
HOST = settings.host
PORT = settings.port
ENABLE_OCR = settings.enable_ocr
IMAGE_MAX_BYTES = settings.image_max_bytes
LLM_TIMEOUT_SECONDS = settings.llm_timeout_seconds
EMBEDDING_TIMEOUT_SECONDS = settings.embedding_timeout_seconds
MAX_AGENT_RETRIES = settings.max_agent_retries

SYSTEM_PROMPT = """你是一位资深网络设备配置与故障排查专家。

回答规则：
1. 优先依据提供的知识库内容；找不到依据时明确说明，不要编造命令。
2. 说明厂商和平台版本；不确定时标注不确定性。
3. 配置命令必须给出完整语法、参数说明和必要的验证命令。
4. 对清空配置、删除 VLAN、关闭接口、重启设备等操作给出风险提示，不建议直接执行。
5. 回答结构为：直接结论、命令或排查步骤、命令说明、依据与风险提示。
"""

OCR_LANGUAGES = ["ch_sim", "en"]
