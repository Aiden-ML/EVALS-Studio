# EVALS-Studio

**EVALS-Studio** 是一个面向现代混合型软件（传统后端/数据库业务 + Agent/RAG 智能模块）的**本地优先智能评测编排与人机协同工作台**。

## 核心架构

* **前端工作台**：React 18 + TypeScript + Vite + Tailwind CSS + Zustand，支持 **Agent 对话驱动** 与 **人工自主分层编排** 双轨并行。
* **后端微内核**：Python 3.12 + FastAPI + SQLite（单进程插件化单体），统一管理本地工作空间、Git 仓库（Local Git / GitHub Remote）、多厂商模型网关、模板持久化与外部需求文档解析。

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

### 3. 运行后端测试

```bash
cd backend
uv sync --extra dev
uv run pytest -v
```
