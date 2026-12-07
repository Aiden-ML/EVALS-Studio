# 系统架构与核心设计

**EVALS-Studio** 采用**本地优先单进程微内核架构**（FastAPI + SQLite WAL + React 18），将评测引擎、分层编排器与 Agent 调度清晰解耦，兼顾零运维门槛与高可扩展性。

---

## 1. 总体架构图

```mermaid
flowchart TD
    UI["React 18 + TS 双轨工作台\n(AgentWorkspace & AutonomousWorkspace)"]

    subgraph API["FastAPI 微内核网关 (/api/*)"]
        Guard["安全中间件 & Guardrails\n(可选 API Token / SSRF / 路径校验 / 脱敏)"]
        RouterL1["L1 确定性硬路由\n(@模板 / /Skill / #SHA / 附件)"]
        TasksAPI["Tasks REST & SSE 推流"]
        CapAPI["Capabilities & Config API"]
    end

    subgraph Core["核心编排与 Agent 层"]
        AgentLoop["强类型 Agent Loop 适配层\n(Tools + ModelRetry + Completion Verifier)"]
        Orch["原生异步分层编排器\n(层间串行 + 层内并发 + Fail-Fast + SQLite 断点)"]
        Reporter["Jinja2 报告渲染 & 本地落盘"]
    end

    subgraph Plugins["18 项原子能力插件 (backend/app/capabilities/)"]
        Cat1["代码审阅与静态安全 (5)"]
        Cat2["黑盒与接口契约 (3)"]
        Cat3["集成与系统并发 (4)"]
        Cat4["回归与需求验收 (2)"]
        Cat5["AI 能力与安全评测 (4)"]
    end

    subgraph Engines["白标化引擎适配层 (backend/app/engines/)"]
        Eng["静态 AST/安全 · OSV 供应链 · OpenAPI Fuzz\n集成套件执行器 · 异步压测 · AI 质量指标"]
    end

    DB[("SQLite (WAL)\n仓库 / 模型 / 模板 / 任务断点 / 对话")]

    UI -->|REST + SSE| Guard
    Guard --> RouterL1
    Guard --> TasksAPI
    Guard --> CapAPI

    RouterL1 -->|命中 @固定模板| Orch
    RouterL1 -->|开放指令| AgentLoop
    AgentLoop -->|run_eval_pipeline| Orch
    TasksAPI --> Orch
    Orch --> Plugins
    CapAPI --> Plugins
    Plugins --> Engines
    Orch --> Reporter
    Orch --> DB
    API --> DB
```

---

## 2. 四大核心设计原则

### 2.1 微内核与白标引擎隔离
- **业务与引擎解耦**：所有第三方分析引擎与 SDK 全部收敛在 `backend/app/engines/` 薄适配层中，并采用**惰性加载**（后端冷启动 `< 1s`）。
- **统一插件契约**：18 项原子能力均继承 `BaseCapability`（`backend/app/capabilities/base.py`），统一接受 `EvalContext`、返回结构化 `CapabilityResult`（状态、耗时、指标、缺陷列表、日志），由 `registry.py` 统一挂载内核超时熔断与异常隔离。

### 2.2 原生异步分层编排器（Step 3）
`backend/app/core/orchestrator.py` 是系统的流水线发动机，零外部重框架依赖：
- **外层串行 + 上下文透传**：阶段之间严格串行执行，前序阶段产出的 `findings` 自动汇入下游阶段的 `prior_findings`（典型链路：`cap-dual` 盲审 → `cap-fact` 逐条去伪）。
- **内层真并发**：同阶段内的多项能力通过 `asyncio.gather` 并发执行，任一能力异常不会拖垮同层其他能力。
- **失败熔断（Fail-Fast）**：开启熔断时，一旦某阶段出现 `BLOCK` / `ERROR`，立即跳过后续阶段并汇总报告；关闭时则继续跑完所有阶段。
- **SQLite 单表断点与孤儿恢复**：每完成一个阶段自动将 `completed_layer_idx`、`prior_findings` 与阶段结果写入 `tasks.checkpoint_json`，支持中途取消、断点续跑；服务重启时 `recover_orphaned_running_tasks` 自动识别中断任务并转为可续跑状态。
- **多订阅者 SSE 总线（`TaskEventBus`）**：新连接先推 SQLite 当前快照，再无缝接续实时增量事件，且严格保证 `100%` 终态快照先于 `task_completed` 到达，杜绝前端丢终态。

### 2.3 三段式 Agent 混合控制（Step 4）
`AgentWorkspace` 不盲目把一切都交给大模型，而是采用**确定性优先 + 强类型循环 + 完成门禁**三段式架构：
1. **L1 确定性硬路由（`core/agent_router.py`）**：纯代码 0ms 解析 `@评测模板`、`《报告模板》`、`/Skill`、`#SHA` 与附件；命中 `@模板` 直接走步骤 3 编排器，保证 100% 服从固定顺序。
2. **强类型 Tool-Calling 循环（`engines/agent_loop_engine.py`）**：开放式指令进入成熟强类型 Agent Loop，提供 `inspect_repo`、`read_repo_file`、`list_eval_catalog`、`run_eval_pipeline` 四个受控工具，支持 `ModelRetry` 自动自纠错与 `UsageLimits` 步数熔断。
3. **Completion Verifier 强制完成门禁**：代码级 `output_validator` 校验——当用户意图为评测/审计/扫描时，如果模型未真实调用过 `run_eval_pipeline` 就尝试直接输出结论，门禁将拒绝结束并强制打回重调工具。
4. **人机互动消息队列与审批门禁（`core/hitl_manager.py`）**：Agent 运行中支持用户持续往 FIFO 队列注入补充指令（或消费前撤回），框架在每个工具返回边界与 `output_validator` 终态门禁前自动消费注入；开启「人工审批」后，启动评测流水线前会暂停等待人工批准（可附带意见或微调层编排）、驳回让模型自纠错调整，或一键协同中止 Agent 与底层编排任务。

### 2.4 单一数据源持久化（SQLite WAL）
所有核心状态（仓库与提交缓存、模型配置及本地加密/掩码密钥、评测与报告模板、编排任务与断点、对话富文本记录、上传附件解析文本）均持久化在 `backend/data/evals_studio.db`（WAL 模式），前端无任何假 Mock 状态，刷新页面即可完整恢复上下文。
