# EVALS-Studio

[![EVALS-Studio CI](https://github.com/Aiden-ML/EVALS-Studio/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/Aiden-ML/EVALS-Studio/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**EVALS-Studio** 是一个面向现代混合型软件（传统后端 / API / 数据库业务 + Agent / RAG 智能模块）的**本地优先智能评测编排与人机协同工作台**。

## 核心架构

* **前端工作台**：React 18 + TypeScript + Vite + Tailwind CSS + Zustand，提供 **Agent 对话驱动** 与 **无限画布自主分层编排** 双轨并行。
* **后端微内核**：Python 3.12 + FastAPI + SQLite（WAL 单进程插件化单体），统一管理本地工作空间、Git 仓库（Local Git / GitHub Remote）、多厂商模型网关、模板持久化与外部需求文档解析。
* **全生命周期 18 项原生原子评测能力**（5 大阶段）：
  1. **代码审阅与静态安全（5）**：双模型交叉审阅、Fact-Check 核验、AST 代码规范与死代码、安全漏洞与鉴权审计、依赖包 CVE 供应链扫描（SCA）
  2. **黑盒与接口契约测试（3）**：等价类划分、边界值与极值爆破（OpenAPI Fuzz）、接口契约与影响面分析
  3. **集成与系统并发测试（4）**：HTTP + SQL 落库校验、多步业务场景链路、并发竞态与幂等探针、接口延迟与负载性能基线（RPS / P95 / P99 / SLA）
  4. **回归执行与需求验收（2）**：Git Worktree 隔离存量测试回归、PRD / AC 需求验收核验
  5. **AI 能力与安全评测（4）**：RAG 检索召回与精度、RAG 防幻觉与拒答、Agent 工具准确率、Agent 任务完成与红队攻防

## 快速启动

### 1. 启动后端 (`http://127.0.0.1:8000`)

```bash
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. 启动前端 (`http://localhost:5173`)

```bash
npm install
npm run dev
```

### 3. 本地质量门禁与自动化测试

```bash
# 前端类型检查与构建
npx tsc -b && npm run build

# 后端静态规范、安全扫描与全量测试
cd backend
uv sync --extra dev
uv run ruff check app tests
uv run bandit -r app -ll -q
uv run pytest -v
```
