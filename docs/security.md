# 安全规范与合规说明

EVALS-Studio 默认面向本地研发环境，同时内置了面向团队局域网与开源发布的多层安全防线。

---

## 1. 接口访问控制（防止接口裸奔）

- **默认本地模式**：后端默认仅绑定 `127.0.0.1:8000`，CORS 严格限制在 `localhost:5173` / `127.0.0.1:5173`（及预览端口 `4173`）。
- **团队 / 局域网部署鉴权**：如需通过 `--host 0.0.0.0` 对团队开放，只需在 `backend/.env` 中设置强随机密钥：
  ```env
  EVALS_API_TOKEN=your-strong-random-secret
  EVALS_ENABLE_API_DOCS=false
  ```
  开启后：
  - 除 `GET /api/health` 探针外，所有 `/api/*` 请求均通过常时间比对（`hmac.compare_digest`）校验 `Authorization: Bearer <token>`、`X-API-Key: <token>` 或 SSE `?token=<token>`；
  - 可将 `EVALS_ENABLE_API_DOCS=false` 关闭公开的 `/docs` 与 `/openapi.json` 页面。

---

## 2. 内核安全护栏（Guardrails）

| 防护维度 | 实现位置 | 防护规则 |
| :--- | :--- | :--- |
| **密钥脱敏与零回传** | `core/guardrails.py`、`serializers.py` | 模型 API Key 仅存本地 SQLite，接口响应永久脱敏掩码（`sk-xxx...xxxx`）；出站 Prompt 与持久化报告前自动脱敏 `sk-*`、`ghp_*`、`AKIA*`、私钥块及 `password=` 字段 |
| **报告目录防穿越** | `core/guardrails.py` (`validate_report_dir`) | 拒绝含 `..` 穿越段、空字节及受保护系统目录（`/etc`、`/usr`、`C:\Windows`、`C:\Program Files` 等） |
| **只读文件防越权** | `engines/agent_loop_engine.py` (`read_repo_file`) | 严格使用 `Path.resolve().is_relative_to(repo_root)` 限制 Agent 只读访问当前仓库内部文件 |
| **跨仓附件隔离** | `routers/capabilities.py`、`core/agent_router.py` | 加载上传文档正文时强制按 `repo_id` 过滤，杜绝跨项目 IDOR 越权读取 |
| **出站 SSRF 防护** | `core/guardrails.py` (`validate_outbound_url`) | 自定义模型网关 `baseUrl`、性能压测与契约 Fuzz 均仅允许 `http://` / `https://`，显式拦截 `file://` 及云元数据地址（`169.254.169.254`、`metadata.google.internal` 等） |
| **代码回归隔离** | `services/sandbox_service.py` | 存量测试在临时只读 `git worktree` 中运行，退出时自动强制清理，零污染用户工作区 |
| **防失败放行（Fail-Closed）** | `capabilities/ai_eval_caps.py`、`engines/agent_loop_engine.py` | 裁判返回畸形 JSON 时报 `ERROR` 绝不给默认高分；Agent 评测意图下未调用评测工具禁止结束 |

---

## 3. 前端字体与开源版权合规核查

- **零多余字体打包**：`package.json` 与生产构建产物 `dist/assets/` 中**不包含任何 `.woff2` / `.ttf` 字体文件或第三方字体包**，亦无外链 Google Fonts CDN（离线/内网零阻塞）。
- **字体栈商用合规**（见 `tailwind.config.js`）：
  - 无衬线体：`Inter`（SIL OFL 1.1 免费可商用）+ 系统内置字体 `PingFang SC` / `Microsoft YaHei` / `system-ui`；
  - 等宽体：`JetBrains Mono`、`Fira Code`（均采用 SIL OFL 1.1 免费可商用）+ `ui-monospace` / `monospace`。
- **敏感文件不入库**：`.gitignore` 与 GitHub Actions `Repository Hygiene & Secret Gate` 双重拦截 `.env`、`*.db`、`*.sqlite`、`backend/bin/`、`backend/data/`、`backend/workspaces/` 与硬编码密钥。
