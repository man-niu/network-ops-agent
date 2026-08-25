"""FastAPI entry point for the network operations Agent."""

import base64
import binascii
import logging
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.agent.graph import run_agent
from app.agent.model_adapter import NetworkOpsLLM
from app.agent.state import new_agent_state
from app.api.errors import ApiError, api_error_handler
from app.config import (
    AVAILABLE_MODELS,
    DEFAULT_MODEL,
    DEEPSEEK_API_KEY,
    ENABLE_OCR,
    HOST,
    IMAGE_MAX_BYTES,
    ONE_API_KEY,
    PORT,
    settings,
)
from app.knowledge_base_loader import load_documents_from_directory, load_single_document
from app.models import ChatRequest, ChatResponse, IngestRequest, IngestResponse, OCRRequest, OCRResponse
from app.observability.tracing import create_trace_id
from app.ocr_processor import ocr_image_from_base64
from app.rag_engine import add_documents, store_info

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="网工小嫚 - 网络运维多模态 Agent",
    description="基于 LangGraph、RAG、OCR 和命令安全检查的网络运维助手",
    version="2.0.0",
)
app.add_exception_handler(ApiError, api_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_, exc: RequestValidationError):
    trace_id = create_trace_id()
    message = exc.errors()[0].get("msg", "请求参数不合法")
    return JSONResponse(
        status_code=400,
        content={"error": {"code": "invalid_request", "message": message, "trace_id": trace_id}},
    )


static_dir = Path(__file__).resolve().parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


def _validate_model(model: str | None, trace_id: str) -> str:
    try:
        return settings.validate_model(model or DEFAULT_MODEL)
    except ValueError as exc:
        raise ApiError("invalid_model", str(exc), trace_id=trace_id) from exc


def _validate_base64_image(image_base64: str | None, trace_id: str) -> bytes | None:
    if not image_base64:
        return None
    try:
        raw = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ApiError("invalid_image", "图片 Base64 数据无效", trace_id=trace_id) from exc
    if not raw:
        raise ApiError("invalid_image", "图片内容为空", trace_id=trace_id)
    if len(raw) > IMAGE_MAX_BYTES:
        raise ApiError("image_too_large", f"图片不能超过 {IMAGE_MAX_BYTES // 1024 // 1024} MB", trace_id=trace_id)
    return raw


def _agent_response(question: str, model: str, trace_id: str, session_id: str = "", image_base64: str | None = None) -> ChatResponse:
    state = new_agent_state(
        question,
        session_id=session_id,
        image_base64=image_base64,
        trace_id=trace_id,
    )
    result = run_agent(state, llm=NetworkOpsLLM(model))
    sources = [citation["filename"] for citation in result.get("citations", [])]
    return ChatResponse(
        reply=result["final_answer"],
        sources=list(dict.fromkeys(sources)),
        model_used=model,
        trace_id=trace_id,
        intent=result["intent"],
        vendor=result["vendor"],
        risk_level=result["risk_level"],
        evidence_score=result["evidence_score"],
        steps=result.get("steps", []),
        fallbacks=result.get("fallbacks", []),
        citations=result.get("citations", []),
    )


@app.get("/", response_class=HTMLResponse)
async def index():
    index_path = static_dir / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>网工小嫚</h1><p>前端页面未找到</p>")


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    trace_id = create_trace_id()
    model = _validate_model(request.model, trace_id)
    _validate_base64_image(request.image_base64, trace_id)
    user_message = next(message for message in reversed(request.messages) if message.role == "user")
    logger.info("agent request trace_id=%s model=%s has_image=%s", trace_id, model, bool(request.image_base64))
    return _agent_response(
        user_message.content,
        model,
        trace_id,
        session_id=request.session_id,
        image_base64=request.image_base64,
    )


@app.post("/api/chat/with-image", response_model=ChatResponse)
async def chat_with_image(
    question: str = Form(""),
    model: str = Form(DEFAULT_MODEL),
    image: UploadFile | None = File(None),
    session_id: str = Form(""),
):
    trace_id = create_trace_id()
    if not question.strip() and image is None:
        raise ApiError("invalid_request", "请提供用户问题或上传图片", trace_id=trace_id)
    validated_model = _validate_model(model, trace_id)
    image_base64 = None
    if image is not None:
        if image.content_type and not image.content_type.startswith("image/"):
            raise ApiError("invalid_image", "仅支持图片文件", trace_id=trace_id)
        content = await image.read()
        if len(content) > IMAGE_MAX_BYTES:
            raise ApiError("image_too_large", f"图片不能超过 {IMAGE_MAX_BYTES // 1024 // 1024} MB", trace_id=trace_id)
        image_base64 = base64.b64encode(content).decode("ascii")
    return _agent_response(question, validated_model, trace_id, session_id=session_id, image_base64=image_base64)


@app.post("/api/ocr", response_model=OCRResponse)
async def ocr_endpoint(request: OCRRequest):
    trace_id = create_trace_id()
    _validate_base64_image(request.image_base64, trace_id)
    if not ENABLE_OCR:
        return OCRResponse(text="OCR 功能已禁用")
    return OCRResponse(text=ocr_image_from_base64(request.image_base64))


@app.post("/api/ingest", response_model=IngestResponse)
async def ingest_documents(request: IngestRequest):
    kb_path = Path(settings.knowledge_base_path).resolve()
    if request.file_path:
        file_path = Path(request.file_path).resolve()
        try:
            file_path.relative_to(kb_path)
        except ValueError as exc:
            raise ApiError("invalid_file_path", "仅允许导入知识库目录内的文件") from exc
        if not file_path.exists():
            raise ApiError("file_not_found", f"文件不存在: {file_path}", status_code=404)
        docs = load_single_document(str(file_path), vendor=request.vendor or "unknown")
    else:
        docs = load_documents_from_directory(str(kb_path), vendor=request.vendor)
    if not docs:
        return IngestResponse(message="未找到可导入的文档，请先将文档放入 knowledge_base 目录")
    add_documents(docs)
    return IngestResponse(chunks_ingested=len(docs), message=f"成功导入或更新 {len(docs)} 个文档片段")


@app.get("/api/models")
async def list_models():
    provider = "one-api" if ONE_API_KEY else ("deepseek" if DEEPSEEK_API_KEY else "none")
    models = AVAILABLE_MODELS if provider != "none" else []
    default = DEFAULT_MODEL if DEFAULT_MODEL in models else (models[0] if models else "")
    return {"models": models, "default": default, "provider": provider}


@app.get("/api/stats")
async def stats():
    info = store_info()
    provider = settings.llm_provider()
    return {
        "documents_in_knowledge_base": info["documents"],
        "store_type": info["store_type"],
        "vector_db_path": info["path"],
        "ocr_enabled": ENABLE_OCR,
        "default_model": DEFAULT_MODEL,
        "provider": provider,
        "agent": "langgraph",
    }


@app.get("/health")
async def health():
    return {"status": "ok", "service": "network-ops-agent"}


def main():
    logger.info("启动网络运维 Agent 服务: http://%s:%s", HOST, PORT)
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
@app.get("/api/runtime")
async def runtime_info():
    """Expose non-sensitive runtime metadata for local demos and diagnostics."""
    llm_base = settings.llm_base_url()
    embedding_base = settings.resolved_embedding_api_base()
    return {
        "llm": {
            "provider": settings.llm_provider(),
            "base_url": llm_base,
            "chat_endpoint": f"{llm_base}/v1/chat/completions",
            "default_model": DEFAULT_MODEL,
            "api_key_configured": bool(ONE_API_KEY or DEEPSEEK_API_KEY),
        },
        "embedding": {
            "provider": settings.embedding_provider(),
            "base_url": embedding_base,
            "endpoint": f"{embedding_base}/v1/embeddings",
            "model": settings.embedding_model,
            "api_key_configured": bool(settings.resolved_embedding_api_key()),
        },
        "agent": "langgraph",
        "ocr_enabled": ENABLE_OCR,
    }
import mimetypes
from app.api.image_validation import is_image_upload
