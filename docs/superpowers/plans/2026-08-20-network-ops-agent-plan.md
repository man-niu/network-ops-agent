# 网络运维多模态 Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将现有网络设备问答服务升级为可演示、可评测、可观测的 LangGraph 多模态 Agent 应用，同时保持现有 API 和静态前端基本兼容。

**Architecture:** 使用 LangGraph 显式编排预处理、意图识别、厂商识别、OCR、混合检索、证据评估、命令安全检查、答案生成和答案校验节点。使用 LangChain Core 的消息、Prompt 和 Runnable 接口适配现有 httpx 模型调用；检索层保留 ChromaDB，并增加关键词召回、元数据过滤、稳定文档 ID 和证据评分。

**Tech Stack:** Python 3.11+, FastAPI, Pydantic 2, httpx, ChromaDB, LangGraph, LangChain Core, pytest, pytest-asyncio, 原生 HTML/CSS/JavaScript。

## Global Constraints

- 保留现有 `GET /`、`GET /health`、`GET /api/models`、`GET /api/stats`、`POST /api/chat`、`POST /api/chat/with-image`、`POST /api/ocr`、`POST /api/ingest`。
- 不使用黑盒式 `AgentExecutor` 作为核心流程，Agent 必须通过 LangGraph 显式定义状态、节点和条件路由。
- 高风险网络命令只做分析和提示，不自动执行设备命令。
- API Key、完整 Prompt、内部异常堆栈和图片原始内容不得写入日志或返回给客户端。
- 图片必须校验 MIME 类型、Base64 格式和最大大小；入库文件必须限制在知识库目录或明确允许的单文件范围。
- 证据不足时必须明确标注不确定性或拒答，不得把无关文档当作可靠依据。
- 每个请求生成 `trace_id`，并记录节点顺序、工具摘要、耗时、重试次数、证据评分和降级路径。
- 运行真实模型不是单元测试前置条件；测试必须能使用 fake model、fake embedding 和内存向量库。
- 当前仓库已经存在但没有历史提交；每个完成的任务使用独立提交，不修改或删除用户已有文件内容之外的无关内容。

---

## 文件结构与职责

实施前将按以下边界创建和修改文件：

```text
app/
├── agent/
│   ├── __init__.py
│   ├── state.py              # AgentState 与节点结果类型
│   ├── graph.py              # LangGraph 图构建和编译
│   ├── nodes.py              # 节点函数
│   ├── routers.py             # 条件边路由函数
│   └── prompts.py             # 分类、改写、生成和校验 Prompt
├── tools/
│   ├── __init__.py
│   ├── knowledge_search.py    # 检索工具
│   ├── ocr.py                 # OCR 工具适配
│   ├── command_security.py    # 命令风险规则
│   ├── device_capability.py   # 厂商/平台能力判断
│   └── citations.py            # 引用构建
├── retrieval/
│   ├── __init__.py
│   ├── hybrid_retriever.py    # 向量+关键词检索
│   ├── reranker.py            # 轻量重排和证据评分
│   └── metadata_filter.py     # 厂商/平台过滤
├── observability/
│   ├── __init__.py
│   ├── tracing.py             # trace_id、节点事件和计时
│   └── logging.py             # 脱敏结构化日志
├── api/
│   ├── __init__.py
│   ├── errors.py              # 统一错误类型和异常处理
│   └── schemas.py             # 扩展后的 API 响应模型
└── 现有模块                 # 只保留兼容入口和底层适配

evaluation/
├── __init__.py
├── cases.json
└── run.py

tests/
├── conftest.py
├── test_config.py
├── test_loader.py
├── test_retrieval.py
├── test_tools.py
├── test_agent_graph.py
├── test_api.py
└── test_evaluation.py
```

---

### Task 1: 建立测试基线、依赖和统一配置

**Files:**
- Modify: `requirements.txt`
- Modify: `app/config.py`
- Modify: `launch.py`
- Modify: `run_server.py`
- Modify: `.env.example`
- Modify: `.gitignore`
- Create: `tests/conftest.py`
- Create: `tests/test_config.py`

**Interfaces:**
- Produces `app.config.get_settings() -> Settings`，并保留现有模块级配置常量作为兼容别名。
- Produces `Settings.allowed_models() -> list[str]`，返回去空格且去重后的模型列表。
- Produces `Settings.validate_model(model: str) -> str`，非法模型抛出 `ValueError`。

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_config.py
from app.config import Settings


def test_settings_trim_and_deduplicate_models():
    settings = Settings(
        available_models=" model-a,model-a, model-b ",
        default_model="model-b",
    )
    assert settings.allowed_models() == ["model-a", "model-b"]
    assert settings.validate_model(" model-a ") == "model-a"


def test_settings_rejects_unknown_model():
    settings = Settings(available_models="model-a", default_model="model-a")
    try:
        settings.validate_model("model-x")
    except ValueError as exc:
        assert "model-x" in str(exc)
    else:
        raise AssertionError("unknown model was accepted")


def test_settings_rejects_invalid_limits():
    try:
        Settings(chunk_size=32, chunk_overlap=40)
    except ValueError as exc:
        assert "chunk_overlap" in str(exc)
    else:
        raise AssertionError("invalid chunk configuration was accepted")
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
python -m pytest tests/test_config.py -q
```

Expected: FAIL because `Settings` and its validation methods do not yet exist.

- [ ] **Step 3: Add dependencies and implement settings**

在 `requirements.txt` 增加：

```text
langgraph
langchain-core
pytest
pytest-asyncio
```

在 `app/config.py` 中创建 Pydantic `Settings`，字段至少包括现有 API、模型、OCR、向量库、分块、检索、图片大小和超时配置。使用 `SettingsConfigDict(env_file=".env", extra="ignore")` 读取环境变量；模型列表在 `allowed_models()` 中清洗；`chunk_overlap < chunk_size`、正数限制和默认模型合法性在模型校验器中检查。

保留：

```python
settings = Settings()
HOST = settings.host
PORT = settings.port
DEFAULT_MODEL = settings.default_model
AVAILABLE_MODELS = settings.allowed_models()
```

删除 `launch.py` 中手工解析 `.env` 的逻辑，让它只负责设置工作目录、导入 app 和启动 Uvicorn。`run_server.py` 也复用 `app.config.settings`，不再单独调用 `load_dotenv`。

更新 `.env.example` 为 UTF-8，并补充：

```text
IMAGE_MAX_BYTES=10485760
LLM_TIMEOUT_SECONDS=120
EMBEDDING_TIMEOUT_SECONDS=30
RETRIEVAL_MIN_SCORE=0.25
MAX_AGENT_RETRIES=1
```

在 `.gitignore` 增加测试缓存、运行日志、请求样例 JSON 和 OCR/编译缓存的忽略规则，但不忽略知识库源文档。

- [ ] **Step 4: Run tests to verify they pass**

Run:

```powershell
python -m pytest tests/test_config.py -q
```

Expected: PASS with three tests.

- [ ] **Step 5: Commit**

```powershell
git add requirements.txt app/config.py launch.py run_server.py .env.example .gitignore tests/conftest.py tests/test_config.py
git commit -m "chore: centralize configuration and test baseline"
```

### Task 2: 修复知识库入库和混合检索

**Files:**
- Modify: `app/knowledge_base_loader.py`
- Modify: `app/rag_engine.py`
- Create: `app/retrieval/__init__.py`
- Create: `app/retrieval/metadata_filter.py`
- Create: `app/retrieval/reranker.py`
- Create: `app/retrieval/hybrid_retriever.py`
- Create: `tests/test_loader.py`
- Create: `tests/test_retrieval.py`

**Interfaces:**
- `load_single_document(file_path: str, vendor: str | None = None) -> list[dict]` 每个 chunk metadata 包含稳定的 `document_id` 和 `content_hash`。
- `HybridRetriever.search(query: str, *, vendor: str | None, platform: str | None, top_k: int) -> list[dict]` 返回按 `score` 降序排列的检索结果。
- `score_document(query: str, content: str, metadata: dict, distance: float | None) -> float` 返回 `[0, 1]` 范围证据分数。
- `build_document_id(file_path: str, chunk_index: int, content_hash: str) -> str` 对同一输入稳定返回相同 ID。

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_loader.py
from app.knowledge_base_loader import build_document_id, chunk_text


def test_chunking_keeps_command_lines_and_has_stable_ids():
    text = "display vlan\n" * 40
    chunks = chunk_text(text, chunk_size=80, overlap=10)
    assert chunks
    assert all("display vlan" in chunk for chunk in chunks)
    first = build_document_id("huawei/vrp.md", 0, "abc123")
    assert first == build_document_id("huawei/vrp.md", 0, "abc123")


def test_overlap_cannot_be_larger_than_chunk_size():
    try:
        chunk_text("a\nb", chunk_size=10, overlap=10)
    except ValueError as exc:
        assert "overlap" in str(exc)
    else:
        raise AssertionError("invalid overlap was accepted")
```

```python
# tests/test_retrieval.py
from app.retrieval.reranker import score_document


def test_vendor_and_command_matches_raise_score():
    score = score_document(
        "华为查看 VLAN",
        "display vlan",
        {"vendor": "huawei"},
        distance=0.2,
    )
    other = score_document(
        "华为查看 VLAN",
        "show ip route",
        {"vendor": "cisco"},
        distance=0.2,
    )
    assert 0 <= other <= 1
    assert score > other
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
python -m pytest tests/test_loader.py tests/test_retrieval.py -q
```

Expected: FAIL because stable ID and retrieval modules do not yet exist.

- [ ] **Step 3: Implement stable ingestion and hybrid retrieval**

在 `knowledge_base_loader.py` 中：

1. 为 `chunk_text` 增加 `chunk_size > 0` 和 `0 <= overlap < chunk_size` 校验。
2. 使用文件相对路径、文件内容 SHA-256、chunk index 生成 `content_hash` 和 `document_id`。
3. metadata 增加 `document_id`、`content_hash`、`platform`（未知时为 `None`）。

在 `metadata_filter.py` 实现：

```python
def matches_metadata(metadata: dict, *, vendor: str | None, platform: str | None) -> bool:
    vendor_ok = not vendor or metadata.get("vendor") in {vendor, "unknown", None}
    platform_ok = not platform or metadata.get("platform") in {platform, "unknown", None}
    return vendor_ok and platform_ok
```

在 `reranker.py` 中对查询 token、命令 token、vendor 命中和向量距离进行归一化评分；不同厂商命令必须降低分数。

在 `hybrid_retriever.py` 中先调用现有 `retrieve` 获取向量候选，再对候选和内存文档执行关键词匹配，去重后按 `score_document` 排序并应用 `RETRIEVAL_MIN_SCORE`。

在 `rag_engine.add_documents` 中使用 metadata 的 `document_id`，调用 Chroma `upsert` 或内存 store 的更新逻辑，确保重复执行入库不会无限追加。

- [ ] **Step 4: Run tests to verify they pass**

Run:

```powershell
python -m pytest tests/test_loader.py tests/test_retrieval.py -q
```

Expected: PASS with all loader and reranker tests.

- [ ] **Step 5: Commit**

```powershell
git add app/knowledge_base_loader.py app/rag_engine.py app/retrieval tests/test_loader.py tests/test_retrieval.py
git commit -m "feat: add stable ingestion and hybrid retrieval"
```

### Task 3: 创建 Agent 状态、工具和 LangGraph 工作流

**Files:**
- Create: `app/agent/__init__.py`
- Create: `app/agent/state.py`
- Create: `app/agent/prompts.py`
- Create: `app/agent/routers.py`
- Create: `app/agent/nodes.py`
- Create: `app/agent/graph.py`
- Create: `app/tools/__init__.py`
- Create: `app/tools/knowledge_search.py`
- Create: `app/tools/ocr.py`
- Create: `app/tools/command_security.py`
- Create: `app/tools/device_capability.py`
- Create: `app/tools/citations.py`
- Create: `tests/test_tools.py`
- Create: `tests/test_agent_graph.py`

**Interfaces:**
- `AgentState` 包含 `session_id`、`user_query`、`vendor`、`platform`、`intent`、`image_base64`、`ocr_text`、`rewritten_query`、`retrieved_docs`、`tool_results`、`evidence_score`、`risk_level`、`citations`、`final_answer`、`trace_id`、`retry_count`、`errors`。
- `build_agent_graph(llm: Any | None = None, retriever: Any | None = None) -> CompiledStateGraph`。
- `run_agent(state: AgentState, *, config: dict | None = None) -> AgentState`。
- `check_command_security(text: str) -> dict` 返回 `{"risk_level": "low|medium|high", "matches": list[str], "message": str}`。
- `lookup_device_capability(vendor: str | None, platform: str | None, command: str) -> dict` 返回 `{"status": "supported|unknown|mismatch", "reason": str}`。

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_tools.py
from app.tools.command_security import check_command_security
from app.tools.device_capability import lookup_device_capability


def test_destructive_command_is_high_risk():
    result = check_command_security("erase startup-config")
    assert result["risk_level"] == "high"
    assert result["matches"]


def test_known_huawei_command_is_supported():
    result = lookup_device_capability("huawei", "vrp", "display vlan")
    assert result["status"] == "supported"
```

```python
# tests/test_agent_graph.py
from app.agent.graph import run_agent


def test_agent_routes_to_second_retrieval_only_once(fake_retriever, fake_llm):
    state = {
        "session_id": "s1",
        "user_query": "华为查看 VLAN",
        "vendor": None,
        "platform": None,
        "intent": "",
        "image_base64": None,
        "ocr_text": "",
        "rewritten_query": "",
        "retrieved_docs": [],
        "tool_results": [],
        "evidence_score": 0.0,
        "risk_level": "low",
        "citations": [],
        "final_answer": "",
        "trace_id": "t1",
        "retry_count": 0,
        "errors": [],
    }
    result = run_agent(state, retriever=fake_retriever, llm=fake_llm)
    assert result["final_answer"]
    assert result["retry_count"] <= 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
python -m pytest tests/test_tools.py tests/test_agent_graph.py -q
```

Expected: FAIL because the Agent modules, fixtures and tools do not yet exist.

- [ ] **Step 3: Implement tools and graph nodes**

在 `state.py` 用 `TypedDict` 定义完整状态和默认状态工厂 `new_agent_state(...)`。

在 `command_security.py` 使用明确规则表，至少覆盖：

```python
HIGH_RISK_PATTERNS = (
    "erase startup-config",
    "write erase",
    "delete vlan",
    "reload",
    "reboot",
    "shutdown",
)
```

在 `device_capability.py` 建立最小厂商命令映射，至少包含 Cisco `show vlan`、Huawei/H3C `display vlan`、Junos `show vlans`，未知命令返回 `unknown`。

在 `knowledge_search.py`、`ocr.py`、`citations.py` 中分别适配检索器、现有 OCR 函数和引用去重逻辑。工具结果全部返回结构化字典，不抛出可直接暴露内部堆栈的异常。

在 `nodes.py` 实现：

```python
def preprocess_node(state: AgentState) -> dict: ...
def classify_intent_node(state: AgentState, llm: Any) -> dict: ...
def detect_vendor_node(state: AgentState, llm: Any) -> dict: ...
def ocr_node(state: AgentState) -> dict: ...
def retrieve_knowledge_node(state: AgentState, retriever: Any) -> dict: ...
def evaluate_evidence_node(state: AgentState) -> dict: ...
def rewrite_query_node(state: AgentState, llm: Any) -> dict: ...
def security_check_node(state: AgentState) -> dict: ...
def generate_answer_node(state: AgentState, llm: Any) -> dict: ...
def validate_answer_node(state: AgentState, llm: Any | None) -> dict: ...
```

在 `routers.py` 实现：

```python
def route_after_evidence(state: AgentState) -> str:
    if state["evidence_score"] < 0.25 and state["retry_count"] < 1:
        return "rewrite_query"
    if state["intent"] in {"command_lookup", "troubleshooting", "configuration_review"}:
        return "security_check"
    return "generate_answer"
```

在 `graph.py` 使用 `StateGraph(AgentState)` 注册节点和条件边；查询改写最多回到检索节点一次；最终统一进入答案生成和校验。

- [ ] **Step 4: Add fake fixtures and run tests**

在 `tests/conftest.py` 增加返回固定文档的 `fake_retriever` 和返回固定 JSON/文本的 `fake_llm`，避免测试调用外部 API。

Run:

```powershell
python -m pytest tests/test_tools.py tests/test_agent_graph.py -q
```

Expected: PASS；Agent 图至少能完成一次正常路径，并且不会超过一次二次检索。

- [ ] **Step 5: Commit**

```powershell
git add app/agent app/tools tests/conftest.py tests/test_tools.py tests/test_agent_graph.py
git commit -m "feat: add langgraph network operations agent"
```

### Task 4: 接入 API、统一错误响应和 Trace

**Files:**
- Create: `app/api/__init__.py`
- Create: `app/api/errors.py`
- Create: `app/api/schemas.py`
- Create: `app/observability/__init__.py`
- Create: `app/observability/tracing.py`
- Create: `app/observability/logging.py`
- Modify: `app/models.py`
- Modify: `app/main.py`
- Modify: `app/rag_engine.py`
- Create: `tests/test_api.py`

**Interfaces:**
- `create_trace_id() -> str`
- `TraceRecorder(trace_id: str)`，提供 `event(name: str, status: str, **fields) -> None` 和 `finish() -> list[dict]`。
- `sanitize_log_value(value: Any) -> Any`，脱敏 API Key、Base64 和 Authorization。
- `ApiError(code: str, message: str, status_code: int = 400, trace_id: str | None = None)`。
- `ChatResponse` 新增可选 `trace_id`、`intent`、`vendor`、`risk_level`、`evidence_score`、`steps`、`fallbacks` 字段。

- [ ] **Step 1: Write the failing API tests**

```python
# tests/test_api.py
from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


def test_empty_chat_is_rejected():
    response = client.post("/api/chat", json={"messages": []})
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "invalid_request"
    assert body["error"]["trace_id"]


def test_unknown_model_is_rejected(monkeypatch):
    response = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "查看 VLAN"}], "model": "unknown"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_model"


def test_health_reports_process_status():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
python -m pytest tests/test_api.py -q
```

Expected: FAIL because current errors are plain `detail` responses and the new response fields do not exist.

- [ ] **Step 3: Implement API boundary**

在 `app/api/schemas.py` 定义 `AgentStep`, `FallbackEvent`, `ErrorBody` 和扩展的 `ChatResponse`。为 `ChatRequest` 增加非空消息、最大问题长度和模型字段校验。

在 `app/api/errors.py` 注册 FastAPI exception handler，把 `ApiError` 和未捕获异常转换为：

```json
{
  "error": {
    "code": "invalid_request",
    "message": "请提供用户问题",
    "trace_id": "trace-..."
  }
}
```

在 `tracing.py` 使用 `time.perf_counter()` 记录节点耗时；在 `logging.py` 对键名包含 `key`、`token`、`authorization`、`base64` 的字段进行脱敏。

在 `main.py` 中：

1. `/api/chat` 和 `/api/chat/with-image` 统一构造初始 `AgentState`。
2. 调用 `run_agent`，把状态转换为扩展后的 `ChatResponse`。
3. 校验模型和图片后再调用 Agent。
4. 限制图片最大字节数和 MIME 类型。
5. 保留 `/api/ocr`、`/api/ingest`、`/api/models`、`/api/stats`，让它们使用统一设置和错误格式。

- [ ] **Step 4: Run API tests**

Run:

```powershell
python -m pytest tests/test_api.py -q
```

Expected: PASS；空问题和未知模型返回 400，响应含错误码和 `trace_id`。

- [ ] **Step 5: Commit**

```powershell
git add app/api app/observability app/models.py app/main.py app/rag_engine.py tests/test_api.py
git commit -m "feat: expose agent responses with errors and traces"
```

### Task 5: 增加评测集、离线评测和 Agent 指标

**Files:**
- Create: `evaluation/__init__.py`
- Create: `evaluation/cases.json`
- Create: `evaluation/run.py`
- Create: `tests/test_evaluation.py`
- Modify: `README.md`

**Interfaces:**
- `load_cases(path: str) -> list[dict]`
- `evaluate_case(case: dict, result: dict) -> dict`
- `summarize_results(results: list[dict]) -> dict`
- CLI `python -m evaluation.run --dataset evaluation/cases.json --offline`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_evaluation.py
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
        {
            "reply": "display vlan",
            "sources": ["vrp-basics.md"],
            "risk_level": "low",
        },
    )
    assert result["keyword_hit"] is True
    assert result["source_hit"] is True
    assert result["risk_match"] is True


def test_summary_calculates_rates():
    summary = summarize_results(
        [{"keyword_hit": True, "source_hit": True, "risk_match": True}]
    )
    assert summary["cases"] == 1
    assert summary["keyword_hit_rate"] == 1.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
python -m pytest tests/test_evaluation.py -q
```

Expected: FAIL because the evaluation module does not exist.

- [ ] **Step 3: Implement deterministic evaluation**

在 `cases.json` 至少加入 Cisco、Huawei、H3C 三类文本问题、一个图片 OCR 问题和一个高风险命令检查问题。

`evaluate_case` 只做确定性指标：

```python
def evaluate_case(case, result):
    reply = result.get("reply", "").lower()
    sources = set(result.get("sources", []))
    return {
        "keyword_hit": all(k.lower() in reply for k in case.get("expected_keywords", [])),
        "source_hit": all(s in sources for s in case.get("required_sources", [])),
        "risk_match": result.get("risk_level") == case.get("risk_level"),
    }
```

`summarize_results` 输出 cases、关键词命中率、引用命中率和风险等级准确率；`--offline` 使用 fake Agent 结果，确保没有模型密钥也能验证评测管道。

README 增加本地测试和评测命令：

```powershell
python -m pytest -q
python -m evaluation.run --dataset evaluation/cases.json --offline
```

- [ ] **Step 4: Run evaluation tests**

Run:

```powershell
python -m pytest tests/test_evaluation.py -q
python -m evaluation.run --dataset evaluation/cases.json --offline
```

Expected: 测试 PASS，评测输出 JSON 或表格，包含 cases 和各项 rate。

- [ ] **Step 5: Commit**

```powershell
git add evaluation tests/test_evaluation.py README.md
git commit -m "test: add offline agent evaluation dataset"
```

### Task 6: 更新前端 Agent 状态、错误处理和模型动态化

**Files:**
- Modify: `app/static/index.html`
- Modify: `app/static/script.js`
- Modify: `app/static/style.css`

**Interfaces:**
- 后端响应中的 `steps`, `sources`, `evidence_score`, `risk_level`, `fallbacks` 映射为 UI 状态。
- 页面加载时 `/api/models` 返回的模型列表成为唯一选择来源。

- [ ] **Step 1: Add deterministic browser-facing assertions**

在 `app/static/script.js` 暴露无副作用的 `formatAgentStatus(data)` 和 `formatApiError(response)`，并在 `tests/test_frontend_contract.py` 中以文本契约检查字段和关键 DOM ID：

```python
from pathlib import Path


def test_frontend_contract_contains_agent_fields():
    script = Path("app/static/script.js").read_text(encoding="utf-8")
    html = Path("app/static/index.html").read_text(encoding="utf-8")
    assert "evidence_score" in script
    assert "risk_level" in script
    assert "trace_id" in script
    assert "agent-status" in html
```

- [ ] **Step 2: Run the contract test to verify it fails**

Run:

```powershell
python -m pytest tests/test_frontend_contract.py -q
```

Expected: FAIL because the new Agent status area and response fields are not present.

- [ ] **Step 3: Implement the UI changes**

在 `index.html` 增加 `#agent-status`、`#agent-steps`、`#agent-evidence`、`#agent-risk` 和 `#agent-fallbacks`，作为当前消息的轻量状态区域。

在 `script.js`：

1. 根据 `data.steps` 显示“识别、OCR、检索、检查、生成”等状态。
2. 显示来源标签、证据评分和风险等级。
3. 将统一错误响应转换为用户可读文案，并保留 `trace_id` 供排查。
4. 初始化模型选择框时根据 `/api/models` 动态创建 option，不依赖写死模型。
5. 图片上传前检查浏览器端文件大小，超过限制时立即提示并清理预览。
6. 保留现有命令复制、历史记录和快捷键行为。

在 `style.css` 增加状态区域、风险颜色和移动端布局，保证窄屏不出现横向溢出。

- [ ] **Step 4: Run the contract test**

Run:

```powershell
python -m pytest tests/test_frontend_contract.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add app/static tests/test_frontend_contract.py
git commit -m "feat: show agent progress and evidence in frontend"
```

### Task 7: 完善 Docker、启动文档并做全量验证

**Files:**
- Modify: `Dockerfile`
- Modify: `docker-compose.yml`
- Modify: `requirements.txt`
- Modify: `README.md`
- Create: `tests/test_smoke.py`

**Interfaces:**
- `python -m app.main` 和 `python run_server.py` 使用同一套配置。
- Docker app 容器通过 `/health` 完成健康检查。

- [ ] **Step 1: Write the smoke tests**

```python
# tests/test_smoke.py
from fastapi.testclient import TestClient
from app.main import app


def test_root_and_model_endpoints_are_available():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    models = client.get("/api/models")
    assert models.status_code == 200
    assert "models" in models.json()
```

- [ ] **Step 2: Run the smoke test before deployment changes**

Run:

```powershell
python -m pytest tests/test_smoke.py -q
```

Expected: 若前置任务完成则 PASS；若发现 import 或配置错误，先修复再继续。

- [ ] **Step 3: Align Docker and documentation**

在 `Dockerfile` 中安装 `requirements.txt` 中声明的 LangGraph、LangChain 和测试依赖，并保留 OCR 所需系统库。

在 `docker-compose.yml`：

1. 使用 `.env` 或环境变量注入 API Key，不在文件中保留真实密钥。
2. 为 app 增加 `/health` healthcheck。
3. 保留 ChromaDB 和知识库卷。
4. 确保容器暴露端口与 README 一致。

README 增加：

- Agent 架构图
- 本地启动和 Docker 启动
- 环境变量说明
- 知识库入库
- 测试和离线评测
- Trace 和风险提示说明
- 简历项目描述和可量化指标填写规则

- [ ] **Step 4: Run the complete verification suite**

Run:

```powershell
python -m compileall -q app evaluation ingest.py launch.py run_server.py
python -m pytest -q
python -m evaluation.run --dataset evaluation/cases.json --offline
```

Expected:

- compileall 无输出且退出码为 0
- pytest 全部 PASS
- evaluation 输出 cases、keyword_hit_rate、source_hit_rate 和 risk_match_rate

如果本机 Docker 可用，再运行：

```powershell
docker compose config
```

Expected: 输出规范化 Compose 配置且退出码为 0。

- [ ] **Step 5: Commit**

```powershell
git add Dockerfile docker-compose.yml requirements.txt README.md tests/test_smoke.py
git commit -m "docs: finalize agent deployment and verification"
```

## Spec Coverage Review

- 配置统一、模型校验、图片限制和统一错误响应：Task 1、Task 4。
- 稳定入库、混合检索、元数据过滤、重排和证据阈值：Task 2。
- LangGraph 状态、节点、条件路由、工具协议和最多一次重检索：Task 3。
- OCR、视觉模型降级和工具调用：Task 3、Task 4。
- Trace、脱敏日志和请求指标：Task 4。
- 离线评测集、评测指标和自动化测试：Task 5。
- 前端 Agent 状态、来源、风险和动态模型：Task 6。
- Docker、README、健康检查和全量验证：Task 7。

## Plan Self-Review

- 未发现占位标记或未定义的后续动作。
- 所有跨任务接口都使用一致的函数名、字段名和返回结构。
- 每个任务都有失败测试、实现步骤、通过测试和独立提交。
- 真实模型、外部 Trace 平台和自动执行设备命令均不属于第一阶段硬依赖。
- 第一阶段的七个任务按依赖顺序执行，每个任务结束后都能通过局部测试验证。
