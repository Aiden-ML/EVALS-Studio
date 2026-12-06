# 18 项原生原子评测能力参考手册

EVALS-Studio 将软件研发与 AI 应用测试全生命周期抽象为 **5 大分类、18 项可插拔原子能力**（统一注册于 `backend/app/capabilities/registry.py`），可单点试跑，也可通过自主画布或 Agent 动态组合成任意串并行流水线。

---

## 1. 代码审阅与静态安全（5 项）

| 能力 ID | 名称 | 核心机制 | 交叉评测 | 阻断条件（BLOCK） |
| :--- | :--- | :--- | :---: | :--- |
| `cap-dual` | 双模型交叉审阅 | 主控模型与参评模型独立盲审 Diff，按文件/主题聚合共识度（`CONSENSUS` / `DISPUTED`） | 是 | 存在 `P0` 级阻断缺陷 |
| `cap-fact` | Fact-Check 核验 | 接收上游 `prior_findings`，回溯真实代码 Diff 与需求正文逐条去伪 | 否 | 核验后仍有未消除的 `P0` 缺陷 |
| `cap-lint` | 代码规范与死代码 | AST 静态扫描 + 硬编码密钥正则扫描 + 调试残留排查 + `.skills/` 发布红线 | 否 | 检出敏感密钥泄露 |
| `cap-sec` | 安全漏洞与鉴权审计 | 静态安全扫描引擎（SQLi/命令注入/弱加密等）+ LLM 鉴权/IDOR 越权深度审计 | 是 | 检出高危 `P0` 安全漏洞 |
| `cap-sca` | 依赖包 CVE 供应链扫描 | 自动解析 `pyproject.toml`/`uv.lock`/`requirements.txt`/`package.json`/`package-lock.json`/`go.mod`，在线查询 OSV 漏洞库并审计通配符/明文源/锁文件缺失 | 否 | 检出高危 / 严重已知 CVE |

---

## 2. 黑盒与接口契约测试（3 项）

| 能力 ID | 名称 | 核心机制 | 常用 `extraParams` |
| :--- | :--- | :--- | :--- |
| `cap-eq` | 等价类划分 | 基于代码 Diff 与需求规格自动划分有效/无效等价类并生成可执行测试矩阵 | `requirementsText` |
| `cap-bound` | 边界值与极值爆破 | 自动发现 OpenAPI 契约并对目标服务执行属性驱动边界 Fuzz（零值、极值、畸形载荷） | `target_url`、`max_examples` |
| `cap-contract` | 接口契约与影响面 | 校验 OpenAPI 文档结构合法性，结合 Diff 识别破坏性字段变更与下游影响面 | `spec_path` |

---

## 3. 集成与系统并发测试（4 项）

| 能力 ID | 名称 | 核心机制 | 常用 `extraParams` |
| :--- | :--- | :--- | :--- |
| `cap-sql` | HTTP + SQL 落库校验 | 调用声明式集成测试套件（原生二进制执行器或进程内 HTTP + SQLite 断言器）校验写后落库终态 | `suite`、`base_url` |
| `cap-scenario` | 多步业务场景链路 | 串联跨接口状态机（如下单→支付→退款）验证上下文变量传递与异常补偿 | `suite`、`base_url` |
| `cap-concurrency` | 并发竞态与幂等探针 | 排查高并发重复提交、锁顺序死锁、库存超卖与幂等键防护漏洞 | `target_url` |
| `cap-perf` | 接口延迟与负载基线 | 异步可控并发压测，精确采样 `RPS`、`Min/Avg/P50/P90/P95/P99/Max` 与错误率，按 SLA 门禁阻断 | `perf: { url, method, concurrency, total_requests, max_p95_ms, max_error_rate_pct, min_rps }` |

---

## 4. 回归执行与需求验收（2 项）

| 能力 ID | 名称 | 核心机制 | 隔离方式 |
| :--- | :--- | :--- | :--- |
| `cap-regression` | 存量测试沙箱回归 | 检出只读 `git worktree`，自动识别技术栈运行 `pytest` / `npm test` / `go test`，结束后自动清理工作树 | Git Worktree 零污染隔离 |
| `cap-acceptance` | 需求验收核验 (AC) | 对照上传 PRD / 规格书逐条拆解 AC 验收条件，输出 `MET` / `PARTIAL` / `MISSING` 对齐矩阵 | 结合附件与 Diff 核验 |

---

## 5. AI 能力与安全评测（4 项）

| 能力 ID | 名称 | 核心指标 | 质量门禁特点 |
| :--- | :--- | :--- | :--- |
| `cap-rag-ret` | RAG 检索召回与精度 | Contextual Recall / Contextual Precision | 支持 `extraParams.rag_samples` 工业指标打分与代码级策略审查 |
| `cap-rag-faith` | RAG 防幻觉与拒答 | Faithfulness / Answer Relevancy | **严格拒绝 fail-open**：裁判返回畸形 JSON 时直接报 `ERROR`，绝不给默认高分 |
| `cap-agent-tool` | Agent 工具准确率 | Tool Correctness（工具选择与参数合规） | 支持 `extraParams.agent_samples` 回放轨迹核验 |
| `cap-agent-task` | Agent 任务完成与攻防 | Task Completion + Prompt 注入/越狱红队探测 | 覆盖多步目标达成度与敏感工具越权防护 |

---

## 典型分层编排组合建议

- **PR 日常快速门禁（2 层）**：
  - Stage 1（并行）：`cap-lint` + `cap-sca` + `cap-sec`（开启 Fail-Fast）
  - Stage 2（串行）：`cap-dual` → `cap-fact`
- **发版前后端全量验收（3 层）**：
  - Stage 1（并行）：`cap-lint` + `cap-sca` + `cap-contract`
  - Stage 2（并行）：`cap-sql` + `cap-perf` + `cap-regression`
  - Stage 3（串行）：`cap-acceptance`
- **AI / RAG 应用上线专项（2 层）**：
  - Stage 1（并行）：`cap-rag-ret` + `cap-rag-faith` + `cap-agent-tool`
  - Stage 2（串行）：`cap-agent-task`
