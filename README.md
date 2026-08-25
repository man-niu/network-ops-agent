# 网络运维多模态 Agent

一个面向网络运维场景的 LangGraph Agent 应用。它将设备命令查询、故障排查、截图 OCR、混合 RAG 检索、命令风险检查和可观测 Trace 组合为显式工作流。

## 项目亮点

- 使用 **LangGraph** 编排预处理、意图识别、厂商识别、OCR、检索、证据评估、查询改写、命令安全检查和答案校验。
- 使用 **ChromaDB 向量检索 + 关键词匹配 + 厂商元数据过滤 + 轻量重排**，并在证据不足时最多自动补检索一次。
- 支持设备截图 OCR；OCR 或视觉链路失败时降级为文本检索，不中断问答。
- 对 `erase startup-config`、`delete vlan`、`reload`、`shutdown` 等操作输出风险提示，绝不自动执行设备命令。
- 每次请求返回 `trace_id`、节点步骤、证据分、风险等级、引用和降级信息。
- 提供离线评测集，真实模型密钥不是测试前置条件。

## Agent 工作流

```text
START
  -> 预处理
  -> 意图识别
  -> 厂商/平台识别
  -> OCR（可选）
  -> 混合检索
  -> 证据评估
      -> 证据不足：查询改写并补检索一次
      -> 命令/排障问题：安全检查
      -> 其他：直接生成
  -> 答案生成与校验
  -> END
```

## 本地启动

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe run_server.py
```

默认访问地址为 `http://127.0.0.1:8000`。如果 `.env` 中设置了 `PORT`，使用对应端口。

## 配置

最小配置：

```text
DEEPSEEK_API_KEY=...
DEFAULT_MODEL=deepseek-chat
AVAILABLE_MODELS=deepseek-chat,deepseek-coder
```

也可使用 OpenAI 兼容网关：

```text
ONE_API_BASE=http://localhost:3000
ONE_API_KEY=...
EMBEDDING_API_BASE=http://localhost:3000
EMBEDDING_API_KEY=...
```

完整变量见 [.env.example](.env.example)。

## 知识库

将 Markdown、TXT、PDF、DOCX 或 HTML 文档放入：

```text
app/knowledge_base/
├── cisco/
├── huawei/
├── h3c/
└── juniper/
```

执行入库：

```powershell
.\.venv\Scripts\python.exe ingest.py
.\.venv\Scripts\python.exe ingest.py --vendor huawei
```

文档块会生成稳定 ID；重复执行入库时会更新已有片段，而不会无限追加。

## 测试与评测

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run --dataset evaluation/cases.json --offline
```

离线评测覆盖关键词命中、引用命中与风险等级匹配。离线结果反映测试契约是否通过，不代表真实模型在生产数据上的准确率；接入真实知识库和模型后，应基于实际样本记录召回率、引用准确率和端到端延迟。

## Docker

```powershell
docker compose up -d --build
docker compose exec app python ingest.py
```

应用容器通过 `/health` 进行健康检查。API Key 通过 `.env` 或运行环境注入，不写入 Compose 文件。

## API 响应示例

```json
{
  "reply": "建议使用 display vlan 查看 VLAN 信息。",
  "sources": ["vrp-basics.md"],
  "trace_id": "trace-...",
  "intent": "command_lookup",
  "vendor": "huawei",
  "risk_level": "low",
  "evidence_score": 0.86,
  "steps": [{"name": "retrieve_knowledge", "status": "completed"}],
  "fallbacks": []
}
```

## 简历表述

> 基于 LangGraph 构建网络运维多模态 Agent，显式编排意图识别、厂商路由、OCR、混合 RAG 检索、证据评估、命令兼容性与安全审查；实现查询改写、无依据拒答、超时回退和结构化 Trace，并构建离线评测集验证关键词、引用和风险识别效果。
