# EVALS-Studio 演示用例集 (`examples/`)

本目录提供一套可直接用于体验与验证 **EVALS-Studio** 全生命周期评测能力的标准示例素材。

| 文件 | 适用原子能力 | 用途说明 |
| :--- | :--- | :--- |
| `openapi-order-service.yaml` | `cap-contract`、`cap-bound`、`cap-eq` | 标准 OpenAPI 3.0 订单服务契约，可直接用于契约校验与边界 Fuzz 演示 |
| `integration-suite.yaml` | `cap-sql`、`cap-scenario` | 声明式 HTTP + SQLite 落库集成测试套件示例 |
| `sample-prd.md` | `cap-acceptance`、Agent 对话上传附件 | 包含 `AC-1`～`AC-4` 验收标准的标准需求文档，可在对话工作台通过 `+` 上传体验 |
| `rag-eval-samples.json` | `cap-rag-ret`、`cap-rag-faith`、`cap-agent-tool`、`cap-agent-task` | RAG 检索/防幻觉与 Agent 工具调用评测样本集 |

## 快速体验方式

1. **需求验收演示**：在 `Agent` 工作台点击左下角 `+` 上传 `examples/sample-prd.md`，输入：
   ```text
   /security-audit 请结合这份需求文档验收当前仓库提交，检查是否存在漏实现与安全风险
   ```
2. **契约与集成能力演示**：在调用 `POST /api/capabilities/cap-sql/run` 或自主编排扩展参数时，将 `examples/integration-suite.yaml` 的内容传入 `extraParams.suite`。
3. **AI 评测演示**：将 `examples/rag-eval-samples.json` 中的 `rag_samples` 或 `agent_samples` 传入 `extraParams`，即可触发真实 RAG/Agent 指标打分。
