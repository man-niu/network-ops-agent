# 网络运维多模态 Agent 优化设计

## 1. 项目定位

将现有“网络设备命令查询系统”升级为面向网络运维场景的多模态 Agent 应用，使用 LangGraph 编排可观测的任务流程，使用 LangChain 适配工具、检索器和 Prompt。

项目既解决真实业务问题，也展示 Agent 应用工程能力：

- 文本、图片和多轮上下文输入
- 厂商与设备平台识别
- RAG 检索、查询改写、重排和引用
- OCR 与视觉模型协同
- 网络命令安全审查
- 证据不足拒答、模型降级和失败恢复
- Agent Trace、评测集和自动化测试

不使用黑盒式 `AgentExecutor` 作为核心流程，而是通过 LangGraph 显式定义状态、节点、条件路由和恢复路径。

## 2. 当前项目约束

现有项目采用 Python、FastAPI、httpx、ChromaDB 和静态 HTML/CSS/JavaScript 前端。升级方案保留这些基础设施，避免无关重构。

现有接口继续保留：

- `GET /`
- `GET /health`
- `GET /api/models`
- `GET /api/stats`
- `POST /api/chat`
- `POST /api/chat/with-image`
- `POST /api/ocr`
- `POST /api/ingest`

新增能力优先通过内部模块和兼容字段实现，不要求一次性破坏已有客户端。

## 3. 总体架构

```text
浏览器
  -> FastAPI API
  -> 请求校验与 Trace 初始化
  -> LangGraph Agent
       -> 预处理与意图识别
       -> 厂商/平台识别
       -> OCR 或视觉输入处理
       -> 混合检索
       -> 证据评估
       -> 查询改写与二次检索
       -> 命令能力检查
       -> 命令安全检查
       -> 带引用答案生成
       -> 答案校验
  -> 结构化响应与前端状态展示
```

模块边界：

- `app/agent/`：Agent 状态、图结构、节点和路由
- `app/tools/`：可被 Agent 调用的业务工具
- `app/retrieval/`：混合检索、过滤和重排
- `app/observability/`：Trace、结构化日志和指标
- `evaluation/`：离线评测数据和评测运行器
- `tests/`：单元测试、路由测试和端到端测试

## 4. Agent 状态与工作流

Agent 使用显式状态对象传递上下文：

```python
class AgentState(TypedDict):
    session_id: str
    user_query: str
    vendor: str | None
    platform: str | None
    intent: str
    image_base64: str | None
    ocr_text: str
    rewritten_query: str
    retrieved_docs: list[dict]
    tool_results: list[dict]
    evidence_score: float
    risk_level: str
    citations: list[dict]
    final_answer: str
    trace_id: str
    retry_count: int
    errors: list[str]
```

默认流程：

```text
START
  -> preprocess
  -> classify_intent
  -> detect_vendor
  -> [有图片] ocr_tool
  -> retrieve_knowledge
  -> evaluate_evidence
      ├─ 证据不足且未超过重试上限 -> rewrite_query -> retrieve_knowledge
      ├─ 需要命令检查 -> device_capability_tool -> command_security_tool
      └─ 证据充分或达到重试上限 -> generate_answer
  -> validate_answer
  -> END
```

Agent 最多执行一次查询改写和一次二次检索，避免循环失控。所有节点都记录开始时间、结束时间、状态和错误摘要。

## 5. 工具设计

工具使用明确的输入输出模型，所有工具都在调用前进行参数校验。

### 5.1 `knowledge_search`

输入：

- 查询文本
- 厂商
- 平台
- 返回数量

输出：

- 文档内容
- 文件名
- 厂商和平台元数据
- 相似度或排序分数
- 文档块 ID

### 5.2 `query_rewrite`

将自然语言问题改写为适合网络命令检索的查询，同时保留厂商、平台、协议和故障关键词。

### 5.3 `ocr_tool`

识别截图中的命令、日志、接口、告警和设备信息。OCR 失败时返回结构化错误，Agent 继续使用文本问题处理。

### 5.4 `device_capability_lookup`

判断命令是否适用于目标厂商和平台，输出支持、未知或不匹配状态。

### 5.5 `command_security_check`

识别清空配置、删除 VLAN、关闭接口、重启设备等高风险操作。结果包含风险等级、命中规则和风险说明。

工具只做分析和提示，不自动执行设备命令。

### 5.6 `citation_builder`

将最终使用的文档块去重并转换为可展示引用，引用至少包含文件名、厂商和文档块标识。

## 6. RAG 检索方案

检索链路：

```text
厂商/平台过滤
  -> 向量检索
  -> 关键词检索
  -> 合并去重
  -> 重排
  -> 最低分数阈值
  -> 证据评分
```

实现要求：

- 文档入库生成稳定 ID，重复导入同一文件时更新或跳过
- 元数据包含 `vendor`、`platform`、`filename`、`file_path`、`chunk_index` 和文档哈希
- 向量检索保留现有 ChromaDB
- Embedding 不可用时降级到本地 Embedding 或关键词检索
- 命令类查询同时使用关键词匹配，避免只依赖语义向量
- 返回结果按相似度、关键词命中和厂商匹配综合排序
- 低于阈值的结果不注入 Prompt
- 证据不足时触发一次查询改写和二次检索

答案必须区分：

1. 知识库明确支持的结论
2. 基于通用经验的排查建议
3. 当前资料无法确认的内容

## 7. 多模态处理

图片请求先进行输入校验，包括 MIME 类型、文件大小和 Base64 合法性。

处理策略：

- 默认执行 OCR，提取命令、日志和告警文本
- 配置了视觉模型且当前模型支持视觉时，同时发送图片
- 官方 DeepSeek 文本接口不支持图片时，使用 OCR 文本降级
- OCR 失败时继续进行文本检索和回答
- 前端显示 OCR 处理状态和降级原因

## 8. 模型与失败恢复

统一配置由 `app/config.py` 读取，启动脚本不重复解析 `.env`。

模型调用策略：

- Embedding 使用独立超时
- LLM 使用较长超时
- 网络错误或限流时重试一次
- 重试失败后切换配置的备用模型
- 没有可用模型时返回可读错误
- API 响应不返回原始异常堆栈

模型列表由后端 `/api/models` 动态返回，前端不再依赖写死的模型选项。

## 9. API 与响应

现有接口保持兼容。聊天响应扩展可选字段：

```json
{
  "reply": "最终回答",
  "sources": ["vrp-basics.md"],
  "model_used": "deepseek-ai/DeepSeek-V3.2",
  "trace_id": "trace-...",
  "intent": "command_lookup",
  "vendor": "huawei",
  "risk_level": "low",
  "evidence_score": 0.86,
  "steps": [
    {"name": "retrieve_knowledge", "status": "completed", "duration_ms": 420}
  ],
  "fallbacks": []
}
```

错误响应统一包含：

- 错误类型
- 用户可读消息
- `trace_id`

不包含 API Key、完整 Prompt 或内部堆栈。

## 10. 可观测性

每次请求生成 `trace_id`，使用结构化 JSON 日志记录：

- 请求摘要
- Agent 节点顺序
- 工具调用名称和结果摘要
- 检索数量、分数和耗时
- 模型、重试次数和响应耗时
- 最终证据评分、风险等级和降级路径

初期使用本地结构化日志，不强制引入外部平台。接口预留后续接入 LangSmith 或 OpenTelemetry 的边界。

## 11. 评测与测试

新增 `evaluation/cases.json` 和 `evaluation/run.py`。

样例字段：

```json
{
  "question": "华为交换机如何查看 VLAN",
  "vendor": "huawei",
  "expected_keywords": ["display vlan"],
  "required_sources": ["vrp-basics.md"],
  "risk_level": "low"
}
```

评测指标：

- 检索召回率
- 关键词命中率
- 引用准确率
- 无依据回答率
- 厂商命令混淆率
- 平均响应耗时
- 工具调用成功率
- Agent 平均循环次数

测试覆盖：

- 配置加载和模型列表
- 文档分块和稳定 ID
- 向量/关键词检索
- 工具参数校验
- Agent 条件路由
- 证据不足时的二次检索
- 高风险命令识别
- LLM 超时和备用模型降级
- API 端到端请求

## 12. 前端展示

保留现有静态前端，在聊天响应中增加可选的 Agent 状态区域：

- 当前处理阶段
- OCR 是否成功
- 检索来源和证据评分
- 调用过的工具摘要
- 命令风险等级
- 降级路径

用户可见信息保持简洁，不展示内部 Prompt 和敏感参数。命令继续支持复制，引用文档可以展开查看。

## 13. 安全与边界

- `.env` 和 API Key 不写入日志、响应或评测结果
- 图片类型和大小必须限制
- 入库文件路径必须限制在知识库目录或明确允许的文件范围
- 高风险命令只做提示，不自动执行
- Prompt 中的外部文档内容视为不可信数据，不能覆盖系统规则
- 无可靠证据时拒答或明确标注不确定性

## 14. 验收标准

第一阶段完成后应满足：

1. 现有聊天、图片、OCR、模型列表和知识库接口继续可用。
2. Agent 能完成意图识别、检索、证据判断、答案生成和引用输出。
3. 证据不足时最多自动补检索一次。
4. 高风险命令能被识别并输出风险提示。
5. 模型或 OCR 失败时有明确降级路径。
6. 每次请求都有 `trace_id` 和节点执行记录。
7. 前端能动态展示实际可用模型和 Agent 处理状态。
8. 评测脚本和自动化测试可以在无真实模型密钥时运行基础用例。
9. README 能说明本地启动、Docker 启动、知识库入库、评测和测试方式。

## 15. 简历项目表述

项目名称：网络运维多模态 Agent 助手

推荐表述：

> 基于 LangGraph 构建网络运维多模态 Agent，编排意图识别、厂商路由、OCR、混合 RAG 检索、证据评估、命令能力检查与安全审查等节点；通过查询改写、重排、引用生成和无依据拒答提升网络命令问答可靠性；实现 LLM 超时重试、备用模型降级、结构化 Trace 和离线评测集，支持文本与设备截图的多轮故障排查。

实际评测完成后，再补充真实的召回率、引用准确率、响应耗时和命令命中率，不虚构量化数据。
