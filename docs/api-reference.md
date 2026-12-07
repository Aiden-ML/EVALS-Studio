# 后端 REST & SSE API 参考

后端基于 **FastAPI** 提供统一 REST 与 Server-Sent Events（SSE）接口，默认监听 `http://127.0.0.1:8000`。

> 当 `backend/.env` 中配置了 `EVALS_API_TOKEN` 时，除 `GET /api/health` 外所有 `/api/*` 接口均需携带 `Authorization: Bearer <token>`、`X-API-Key: <token>` 或 SSE 查询参数 `?token=<token>`。

---

## 1. 系统引导与全局配置

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| `GET` | `/api/health` | 健康检查，返回服务状态（始终免鉴权） |
| `GET` | `/api/bootstrap` | 一次性拉取工作台初始化数据（仓库、对话、模型、模板、任务、归档、Skills、18 项能力） |
| `PATCH` | `/api/settings` | 更新全局默认报告落盘目录 `defaultReportDir`（含路径穿越与系统目录校验） |

---

## 2. 原子能力

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| `GET` | `/api/capabilities` | 获取全部 18 项已注册原子能力元数据 |
| `POST` | `/api/capabilities/{cap_id}/run` | 单点即时试跑指定能力，可选渲染并落盘 Markdown 报告 |

**单能力试跑请求示例**：
```json
{
  "repoId": "repo-evals-studio",
  "branch": "dev",
  "commitSha": "HEAD",
  "evalMode": "交叉评测",
  "persistReport": true,
  "extraParams": {
    "perf": {
      "url": "http://127.0.0.1:8000/api/health",
      "concurrency": 5,
      "total_requests": 20,
      "max_p95_ms": 300
    }
  }
}
```

---

## 3. 分层编排任务与实时 SSE（Step 3）

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| `GET` | `/api/tasks` | 查询历史任务（支持 `repoId` / `driver` / `status` 筛选） |
| `GET` | `/api/tasks/{task_id}` | 获取单个任务完整详情（含 `stages`、`logs`、`reportMarkdown`、`canResume`） |
| `POST` | `/api/tasks/run` | 创建并异步启动多层编排任务（校验层数 `<= 12`、能力总数 `<= 36`、能力 ID 合法性） |
| `GET` | `/api/tasks/{task_id}/stream` | 订阅任务实时 SSE 事件流（`text/event-stream`） |
| `POST` | `/api/tasks/{task_id}/cancel` | 中止运行中的任务并保留已完成阶段断点 |
| `POST` | `/api/tasks/{task_id}/resume` | 从 SQLite 断点继续执行未完成阶段 |
| `DELETE` | `/api/tasks/{task_id}` | 删除任务记录 |

**任务 SSE 事件类型**：
- `snapshot`：完整 `TaskRecordOut` 快照（首次连接立即发送，后续每个能力/阶段状态变化推送，且保证 `100%` 终态快照先于 `task_completed` 到达）
- `stage_started` / `cap_finished` / `stage_finished`：细粒度生命周期事件
- `task_completed`：终态通知（`{ taskId, status, gate, reportPath }`）

---

## 4. Agent 对话实时流与人机互动消息队列（Step 4 + HITL）

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| `POST` | `/api/agent/chat/stream` | 混合路由 Agent 对话 SSE 接口（支持 `@评测模板`、`《报告模板》`、`/Skill`、`#SHA`、`attachmentIds` 与 `requireApproval`） |
| `GET` | `/api/agent/runs/{run_id}` | 查询活跃或近期 Agent 会话状态（含排队指令与待审批门禁） |
| `POST` | `/api/agent/runs/{run_id}/queue` | 运行中实时入队人工插队指令（Steering Queue，最多 20 条，在下一工具或校验边界自动注入） |
| `DELETE` | `/api/agent/runs/{run_id}/queue/{item_id}` | 在 Agent 消费前撤回指定排队指令 |
| `POST` | `/api/agent/runs/{run_id}/approval` | 批准（可选修改 `editedLayers`）或驳回暂停中的人工审批门禁 |
| `POST` | `/api/agent/runs/{run_id}/cancel` | 优雅中止运行中的 Agent 会话、待审批门禁及关联编排流水线 |

**Agent SSE 事件类型**：
- `init`：返回会话 `runId`、持久化后的用户消息、服务端分配的 `agentMessageId` 与命中路由模式（`fixed_template` / `autonomous_loop`）
- `thinking`：L1 路由追踪、工具调用过程、人机队列注入记录与模型推理思考增量
- `queue_updated` / `queue_consumed`：人机互动消息队列状态变化与消费回执
- `approval_required` / `approval_resolved`：人工审批门禁暂停请求与审批结果通知
- `stages`：实时桥接自步骤 3 编排器的 `{ taskId, stages, pixelStates, task }`
- `content_delta`：Markdown 总结正文流式分片
- `done` / `cancelled` / `error`：终态持久化事件

---

## 5. 仓库、模型、模板、对话与归档

| 模块 | 主要端点 |
| :--- | :--- |
| **仓库管理** (`/api/repos`) | `GET ""` · `POST ""` · `PATCH /reorder` · `PATCH /{repo_id}` · `POST /{repo_id}/sync` · `GET /{repo_id}/commits/{sha}/diff` · `POST /{repo_id}/archive` · `DELETE /{repo_id}` |
| **模型网关** (`/api/models`) | `GET ""` · `POST /fetch` · `POST /batch` · `PATCH /{model_id}/toggle` · `POST /{model_id}/test` · `DELETE /{model_id}` |
| **模板管理** (`/api/templates`) | `GET/PUT/PATCH(toggle)/DELETE` 分别对应 `/eval` 与 `/report` |
| **对话与附件** (`/api`) | `POST /conversations` · `PATCH /conversations/{id}` · `POST /conversations/{id}/archive` · `DELETE /conversations/{id}` · `POST /attachments`（`multipart/form-data`，限 20MB） |
| **归档管理** (`/api/archive`) | `GET ""` · `POST /repos/{id}/restore` · `DELETE /repos/{id}` · `POST /chats/{id}/restore` · `DELETE /chats/{id}` |

---

## 6. 通用错误码

| 状态码 | 含义 |
| :---: | :--- |
| `400` | 参数校验失败（空编排、非法能力 ID、路径穿越、不允许的报告目录或对已完成任务重复续跑） |
| `401` | 开启 `EVALS_API_TOKEN` 后缺少或提供了无效 Token |
| `404` | 仓库、对话、任务、模型或原子能力不存在 |
| `413` | 上传附件超过 20 MB 大小上限 |
