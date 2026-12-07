# 开发者贡献与维护指南

本文档面向希望阅读源码、新增原子能力或参与开源维护的开发者。

---

## 1. 标准目录结构

```text
EVALS-Studio/
├── .github/
│   ├── workflows/ci.yml           # 3-Job 自动化 CI（前端构建 / 后端 Lint+Bandit+Pytest / 仓库卫生门禁）
│   └── PULL_REQUEST_TEMPLATE.md   # 单人/团队 PR 自检清单
├── .skills/                       # 内置工作区 Skill 规范（/security-audit, /open-code-review 等）
├── docs/                          # 技术文档中心（可直接接入文档展示页）
├── examples/                      # 标准演示素材（OpenAPI 契约、集成套件、PRD、AI 样本集）
├── src/                           # 前端 React 18 + TypeScript + Zustand + Tailwind
│   ├── api/client.ts              # 统一 REST + SSE 客户端
│   ├── store/useEvalsStore.ts     # 全局状态管理与实时流订阅
│   └── components/
│       ├── AgentWorkspace.tsx     # Agent 对话轨工作台
│       ├── AutonomousWorkspace.tsx# 自主分层编排工作台
│       ├── TopBar.tsx             # 顶部双轨切换与运行态指示
│       ├── modals/                # 仓库、模型、模板、任务、归档/搜索弹窗
│       ├── shared/                # PipelineCanvas 无限画布、GitHubCommitList
│       └── ui/                    # 基础 UI 原子组件与 Markdown 渲染器
└── backend/                       # 后端 Python 3.12 + FastAPI + SQLite 微内核
    ├── .env.example               # 环境变量配置模板（复制为 .env 使用，绝不提交真实密钥）
    ├── pyproject.toml             # 依赖、Ruff 与 Pytest 统一配置
    ├── app/
    │   ├── main.py                # FastAPI 入口、生命周期迁移、可选 Token 中间件
    │   ├── config.py              # Pydantic Settings 环境配置
    │   ├── database.py            # SQLite WAL 引擎与增量迁移
    │   ├── models_db.py           # SQLAlchemy ORM 表定义
    │   ├── schemas.py             # Pydantic API 请求/响应模型
    │   ├── serializers.py         # ORM -> Schema 序列化与密钥掩码
    │   ├── core/                  # 微内核核心（guardrails, reporter, orchestrator, agent_router）
    │   ├── capabilities/          # 5 大分类 × 18 项原子能力插件与注册中心
    │   ├── engines/               # 白标化外部引擎薄适配层（静态/安全/SCA/Fuzz/套件/压测/AI/Agent Loop）
    │   ├── routers/               # REST & SSE 路由层
    │   └── services/              # Git、多厂商 LLM 网关、工作空间与沙箱服务
    └── tests/                     # 完整自动化测试套件（全部通过 pytest 离线可重复执行）
```

---

## 2. 如何新增一项原子评测能力（3 步扩展）

1. **编写能力插件**：在 `backend/app/capabilities/` 对应分类文件中继承 `BaseCapability`，定义 `meta = CapabilityMeta(...)` 并实现 `async def execute(self, ctx: EvalContext) -> CapabilityResult`。
2. **注册到内核**：在 `backend/app/capabilities/registry.py` 的 `_REGISTERED_CAPABILITIES` 中加入实例（前端通过 `/api/bootstrap` 动态拉取，只需在 `src/components/shared/PipelineCanvas.tsx` 的 `CAP_DETAIL_MAP` 补充中文详情即可）。
3. **补充自动化测试**：在 `backend/tests/` 中添加至少 1 个离线确定性单测覆盖正常与异常路径。

---

## 3. 如何新增工作区 Skill（`/` 命令）

在根目录 `.skills/<your-skill-name>/SKILL.md` 下新建 Markdown 文件：

```markdown
---
name: your-skill-name
description: 一句话说明该 Skill 的检查重点
---

# 具体规则清单
1. ...
```

后端会自动扫描 `.skills/` 并在前端 `/` 命令面板中实时展示，供 `cap-lint` 与 Agent 对话动态加载。

---

## 4. 代码规范与提交前检查

- **注释规范**：后端模块 docstring 与关键实现注释保持简洁清晰的英文，用户界面提示与评测报告结论保持自然准确的中文。
- **分支模型**：从 `dev` 切出 `feat/*` / `fix/*` / `chore/*` 分支 → 本地门禁全部通过 → `--no-ff` 合并回 `dev` → CI 全绿后发起 `dev → main` PR。
- **提交前本地一键核验**：

```bash
# 1. 前端类型检查、单元测试与构建
npx tsc -b && npm test && npm run build

# 2. 后端 Lint、安全审计与全量单测
cd backend
uv run ruff check app tests
uv run bandit -r app -ll -q
uv run pytest -v
```
