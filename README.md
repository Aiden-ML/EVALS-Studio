# EVALS-Studio

[![EVALS-Studio CI](https://github.com/Aiden-ML/EVALS-Studio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Aiden-ML/EVALS-Studio/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](https://www.python.org/)
[![React 18 + TypeScript](https://img.shields.io/badge/Frontend-React%2018%20%2B%20TS-61DAFB.svg)](https://react.dev/)

**EVALS-Studio** 是一款面向现代混合型软件（传统后端 / API / 数据库业务 + AI Agent / RAG 模块）的**本地优先自动化评测编排与人机协同工作台**。

它把「静态安全扫描、供应链 CVE 审计、OpenAPI 契约与边界 Fuzz、集成落库与性能基线、Git Worktree 回归、需求验收、RAG/Agent 质量评测」统一收口为 **18 项可插拔原子能力**，并提供 **Agent 对话驱动** 与 **无限画布自主编排** 双轨工作体验。

---

## 核心特性

- **双轨协同工作台**
  - **Agent 对话轨**：支持 `@评测模板` 确定性直达、`《报告模板》` 指定输出、`/Skill` 规则注入、`#Commit` 快照锁定与 PDF/MD/代码附件上传；开放指令自动进入强类型 Tool-Calling 循环，内置**强制完成门禁**与**人机互动消息队列（Steering Queue）+ 人工审批门禁**（支持运行中插队注入、撤回、审批修改/驳回自纠错与协同中止）。
  - **自主编排轨**：无限缩放画布，支持拖拽合并并行组、就地插入串行阶段、横向自动拐弯 / 纵向排列切换、失败熔断（Fail-Fast）开关与单能力即时试跑。
- **全生命周期 18 项原生评测能力**
  - 覆盖 **代码审阅与静态安全（5）**、**黑盒与接口契约（3）**、**集成与系统并发（4）**、**回归与需求验收（2）**、**AI 能力与安全评测（4）**，约覆盖后端 / API / AI 应用 90% 日常研发与发布门禁场景。
- **原生异步分层编排 + 实时 SSE**
  - 外层严格串行并跨层透传前序缺陷上下文（如双模型审阅 → Fact-Check 核验），同层多项能力真并发执行；每完成一个阶段自动持久化断点至 SQLite，支持运行中中止、断点续跑与服务重启孤儿恢复。
- **本地优先、开箱可控**
  - 单进程 SQLite WAL 架构，零云端强制依赖；支持多厂商模型动态配置与密钥掩码脱敏，内置报告目录防穿越、SSRF 拦截与可选 API Token 门禁。

---

## 2 分钟快速启动

### 环境要求

- **Python** `>= 3.12`（推荐使用 [`uv`](https://docs.astral.sh/uv/)）
- **Node.js** `>= 20` 与 `npm`
- **Git**（用于本地仓库 Diff 提取与只读 Worktree 回归）

### 1. 克隆项目

```bash
git clone https://github.com/Aiden-ML/EVALS-Studio.git
cd EVALS-Studio
```

### 2. 启动后端服务（`http://127.0.0.1:8000`）

```bash
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> 可选：在 `backend/.env` 中配置 `DEEPSEEK_API_KEY`（或直接在前端「模型配置」弹窗中添加任意 OpenAI / Anthropic 兼容模型）。

### 3. 启动前端工作台（`http://localhost:5173`）

```bash
# 回到项目根目录
npm install
npm run dev
```

浏览器访问 **http://localhost:5173** 即可开始使用。也可以结合 [`examples/`](examples/README.md) 中的示例 PRD、OpenAPI 契约与测试套件快速体验全流程。

---

## 18 项原生评测能力一览

| 生命周期阶段 | 数量 | 能力清单 |
| :--- | :---: | :--- |
| **代码审阅与静态安全** | 5 | 双模型交叉审阅 (`cap-dual`) · Fact-Check 核验 (`cap-fact`) · 代码规范与死代码 (`cap-lint`) · 安全漏洞与鉴权审计 (`cap-sec`) · 依赖包 CVE 供应链扫描 (`cap-sca`) |
| **黑盒与接口契约测试** | 3 | 等价类划分 (`cap-eq`) · 边界值与极值爆破 (`cap-bound`) · 接口契约与影响面 (`cap-contract`) |
| **集成与系统并发测试** | 4 | HTTP + SQL 落库校验 (`cap-sql`) · 多步业务场景链路 (`cap-scenario`) · 并发竞态与幂等探针 (`cap-concurrency`) · 接口延迟与负载基线 (`cap-perf`) |
| **回归执行与需求验收** | 2 | 存量测试沙箱回归 (`cap-regression`) · 需求验收核验 (`cap-acceptance`) |
| **AI 能力与安全评测** | 4 | RAG 检索召回与精度 (`cap-rag-ret`) · RAG 防幻觉与拒答 (`cap-rag-faith`) · Agent 工具准确率 (`cap-agent-tool`) · Agent 任务完成与攻防 (`cap-agent-task`) |

---

## 外部权威基准实测速览（全链路可复现）

基于外部公开数据集（锁定 Commit SHA + `seed=42` 1:1 均衡抽样）与真实绑定公开漏洞仓库实测（完整置信区间、消融实验与误差分析见 [**实测基准报告**](docs/benchmarks.md)）：

| 评测赛道 | 外部基准 / 真实绑定仓库 | 样本量 | 实测核心指标 |
| :--- | :--- | :---: | :--- |
| **静态安全扫描 (`cap-sec`)** | `OWASP-Benchmark/BenchmarkPython` v0.1 | 200 | **TPR `53.0%` · Youden J `30.0%` · F1 `60.2%`**（2.4s）；叠加语义审阅+FactCheck 静态难例误报数 **`8/8 → 1/8 (12.5%)`** |
| **真实漏洞仓端到端** | `erev0s/VAmPI`（直接克隆并绑定） | 4 能力并发 | **2.1s** 实时检出 **20 个已知 CVE (`BLOCK`) + 9 处安全告警 (`BLOCK`) + 23 处 AST 告警** |
| **RAG 防幻觉裁判 (`cap-rag-faith`)** | `RUCAIBox/HaluEval` QA | 60 | **Acc `76.7%` · Precision `86.4%` · F1 `73.1%` · FPR `10.0%`**（10 题 3 轮低温重复判定一致） |
| **Agent 工具校验 & 注入检测** | UC Berkeley `BFCL v4` + UIUC `InjecAgent` | 100 + 60 | 确定性轨迹校验消除 16 例越权漏判后 **`100/100` 全通过**（P50 `1.6 ms`）；InjecAgent DH **`60/60` 检出**（95% CI `≥ 94.0%`） |
| **并发竞态 & Agent HITL** | 真实绑定仓 + 无锁扣库存靶场 | 5 轮 + 12 次实网 | 并发超卖 **`5/5` 轮稳定复现** · 压测 P50 **`±0.5 ms`** · L1 规则路由 **`40/40` 命中** · Agent+HITL **`91.7%` (11/12)** |

---

## 文档导航

完整技术文档已按模块整理至 [`docs/`](docs/README.md)，可直接用于展示页文档站渲染或开发者离线阅读：

- [**快速上手与使用指南**](docs/getting-started.md) — 安装启动、模型与仓库绑定、双轨评测实操与报告导出
- [**系统架构与核心设计**](docs/architecture.md) — 微内核结构、L1 路由 + Agent Loop、分层异步编排与 SQLite 断点机制
- [**18 项原子能力参考手册**](docs/capabilities.md) — 能力 ID、底层引擎、扩展参数与质量门禁规则
- [**后端 REST & SSE API 参考**](docs/api-reference.md) — 全量接口清单、SSE 事件协议与鉴权方式
- [**安全规范与隐私设计**](docs/security.md) — 可选 API Token、路径穿越/SSRF 防护、密钥脱敏与字体合规说明
- [**开发者贡献与维护指南**](docs/development.md) — 目录规范、扩展新能力插件与 `.skills/`、测试与 CI 流程
- [**实测基准报告**](docs/benchmarks.md) — 基于 OWASP、VAmPI、HaluEval、BFCL、InjecAgent 的可复现定量实测数据（含 95% CI 与消融实验）
- [**示例演示素材集**](examples/README.md) — OpenAPI 契约、集成测试套件、需求文档 PRD 与 AI 评测样本

---

## 质量检查与测试

```bash
# 前端类型检查、单元测试与生产构建
npx tsc -b && npm test && npm run build

# 后端静态规范、安全扫描与全量自动化测试
cd backend
uv sync --extra dev
uv run ruff check app tests
uv run bandit -r app -ll -q
uv run pytest -v
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎提交 Issue 与 Pull Request。
