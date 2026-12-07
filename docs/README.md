# EVALS-Studio 技术文档中心

欢迎查阅 **EVALS-Studio** 完整技术文档。本目录面向**终端用户**、**评测工程师**与**二次开发维护者**编写，结构清晰，可直接接入文档展示页进行渲染。

## 文档目录

| 文档 | 目标读者 | 核心内容 |
| :--- | :--- | :--- |
| [快速上手与使用指南](./getting-started.md) | 终端用户 / 测试工程师 | 本地安装、模型配置、仓库绑定、Agent 对话（`@模板`/`/Skill`/上传文档）与自主画布实操 |
| [系统架构与核心设计](./architecture.md) | 架构师 / 开发者 | 前后端总体架构、L1 确定性硬路由 + 强类型 Agent Loop、分层异步编排与 SQLite 断点设计 |
| [18 项原子能力参考手册](./capabilities.md) | 测试工程师 / 开发者 | 5 大阶段 × 18 项能力完整规格、触发参数 `extraParams` 与门禁判定规则 |
| [后端 REST & SSE API 参考](./api-reference.md) | 集成方 / 开发者 | 全量 REST 端点、实时 SSE 推流协议、鉴权方式与错误码规范 |
| [安全规范与合规说明](./security.md) | 安全团队 / 运维 | API Token 防裸奔、SSRF 与报告目录防护、密钥脱敏、工作树隔离与字体开源合规 |
| [开发者贡献与维护指南](./development.md) | 贡献者 / 维护者 | 仓库目录规范、新增能力插件指南、内置 `.skills/` 规范、测试与 CI 流程 |
| [实测基准报告](./benchmarks.md) | 所有用户 / 评审者 | 基于 OWASP、VAmPI、HaluEval、BFCL、InjecAgent 的外部客观基准、消融与误差分析 |

## 推荐阅读路径

- **第一次体验**：先读 [快速上手与使用指南](./getting-started.md)，配合 [`examples/`](../examples/README.md) 跑通第一个评测任务。
- **定制自己的评测流**：查阅 [18 项原子能力参考手册](./capabilities.md) 与 [后端 API 参考](./api-reference.md)。
- **参与代码开发或二次扩展**：查阅 [系统架构与核心设计](./architecture.md) 与 [开发者贡献与维护指南](./development.md)。
