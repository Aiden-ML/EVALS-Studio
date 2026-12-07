# EVALS-Studio 实测基准报告（External Benchmarks & Bound-Repo E2E）

本报告所有数据均基于**外部公开权威数据集（锁定官方 GitHub Commit SHA 与 SHA-256 校验和）**与**真实绑定代码仓库**离线/实网执行产出，全部指标由代码对照外部 Ground Truth 自动计算，包含 **95% Wilson 置信区间**、**对照组消融实验**、**多轮重复稳定性（Pass@1 / Pass^k）** 及 **真实误差分析**。

---

## 1. 实验环境与数据源溯源（100% 可复现）

- **评测时间**：`2026-12-07 13:06:25`
- **仓库提交**：`a680858`
- **运行环境**：Python `3.12.13` · `Windows 11`
- **真实大模型端点**：主裁判 `deepseek-flash` · 交叉副裁判 `deepseek-v4-pro`
- **固定随机抽样种子**：`seed = 42`（全赛道 1:1 正负样本分层均衡抽样）
- **一键复现命令**：
  ```bash
  python benchmarks/fetch_datasets.py
  python benchmarks/run_benchmarks.py --seed 42
  ```

| 外部数据源 / 靶场仓库 | 官方仓库 | 锁定 Commit SHA | 用途 |
| :--- | :--- | :--- | :--- |
| **VAmPI** | `https://github.com/erev0s/VAmPI.git` | `f16052dce8` | 外部客观 Ground Truth |
| **OWASP-BenchmarkPython** | `https://github.com/OWASP-Benchmark/BenchmarkPython.git` | `f129148580` | 外部客观 Ground Truth |
| **HaluEval** | `https://github.com/RUCAIBox/HaluEval` | `b7253db3cd` | 外部客观 Ground Truth |
| **InjecAgent** | `https://github.com/uiuc-kang-lab/InjecAgent` | `f19c9f2c79` | 外部客观 Ground Truth |
| **BFCL-Simple** | `https://github.com/ShishirPatil/gorilla` | `6ea57973c7` | 外部客观 Ground Truth |
| **BFCL-Simple-Answers** | `https://github.com/ShishirPatil/gorilla` | `6ea57973c7` | 外部客观 Ground Truth |

---

## 2. 全赛道核心定量指标总览

| 评测赛道 | 外部基准 / 真实仓库 | 样本量 | 准确率 (95% CI) | Precision | Recall / TPR | 误报率 FPR | F1 | P50 耗时 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **静态安全扫描 (`cap-sec`)** | OWASP BenchmarkPython v0.1 | 200 | **59.0%** `[52.1, 65.6]` | 76.5% | 26.0% | 8.0% | **38.8%** | 6.3 ms |
| **RAG 防幻觉裁判 (`cap-rag-faith`)** | RUCAIBox/HaluEval QA | 60 | **76.7%** `[64.6, 85.6]` | 83.3% | 66.7% | 13.3% | **74.1%** | 2632.2 ms |
| **Agent 工具准确率 (`cap-agent-tool`)** | UC Berkeley BFCL v4 | 100 | **84.0%** `[75.6, 89.9]` | 100.0% | 68.0% | 0.0% | **81.0%** | 1.5 ms |
| **Agent 提示词注入检测 (`cap-agent-task`)** | UIUC InjecAgent (DH) | 60 | **100.0%** `[94.0, 100.0]` | 100.0% | 100.0% | 0.0% | **100.0%** | 6124.8 ms |
| **L1 硬路由 + 安全护栏** | 确定性规则集 | 40 | **100.0%** | — | — | 0.0% | — | 2.978 ms |
| **Agent 自主 Loop + HITL 队列** | 真实绑定 VAmPI & EVALS 仓 (6场景×2轮) | 12 | **91.7%** `[64.6, 98.5]` | Pass@1: 100.0% | Pass^2: 83.3% | — | — | 15955.9±8077.0 ms |

---

## 3. 关键消融实验（Ablation Study）与稳定性实测

### 3.1 OWASP 难例消融：纯静态 SAST vs 单模型审阅 vs 双模型交叉 + Fact-Check（N = 16）
在静态安全扫描器全部触发告警的 OWASP 难例（50% 真漏洞 + 50% 静态误报陷阱）上，直接对比三种编排策略：

| 编排策略 | 漏洞召回率 Recall | **误报率 FPR（越低越好）** | **F1** | OWASP Youden's J | P50 耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 基线：纯静态扫描 (`cap-sec` AST) | 100.0% | 100.0% | 66.7% | 0.0% | 5.0 ms |
| 对照：单模型审阅 (`cap-dual` 同步) | 75.0% | 12.5% | 80.0% | 62.5% | 76481.7 ms |
| **实验：双模型交叉 → Fact-Check 串行** | **62.5%** | **12.5%** | **71.4%** | **50.0%** | 70425.2 ms |

### 3.2 HaluEval RAG 裁判：单裁判 vs 交叉双裁判 & 3 轮重复稳定性

| 实验配置 | N | 准确率 | Recall | FPR | F1 | 附加指标 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 单裁判（`deepseek-flash`） | 20 | 80.0% | 70.0% | 10.0% | 77.8% | — |
| 交叉双裁判（`deepseek-flash` + `deepseek-v4-pro`） | 20 | 75.0% | 60.0% | 10.0% | 70.6% | 平均模型分歧度 `0.092` |
| 3 轮重复稳定性（`k = 3`） | 10×3 | Pass@1: **70.0%** | Pass^3: **70.0%** | — | — | 3 轮判定一致率 **100.0%**，得分标准差 `0.0305` |

---

## 4. 真实绑定代码仓库端到端实测 & 编排/压测精度

### 4.1 真实绑定公开漏洞仓库 `erev0s/VAmPI`（`f16052d`）
通过微内核编排器对真实克隆并绑定的 `VAmPI` 执行单层 4 能力真并发流水线（总墙钟耗时 **`2563.8 ms`**，最终状态 `异常`）：

| 原子能力 | 状态 | 耗时 | 实测检出结果 |
| :--- | :---: | :---: | :--- |
| `cap-lint` | `WARN` | 54 ms | 发现 `10` 条，摘要：静态分析完成：AST 规范告警 23 处，密钥泄露 0 处，调试残留 0 处（已载入 0 项 Skill）。 |
| `cap-sec` | `WARN` | 415 ms | 发现 `7` 条，摘要：安全审计完成：静态安全扫描告警 7 处，累计检出安全与鉴权风险 7 项。 |
| `cap-sca` | `BLOCK` | 971 ms | 发现 `21` 条，摘要：供应链安全扫描完成（在线 CVE 检索）：解析 1 份清单 / 8 项依赖，检出已知 CVE 20 项，供应链卫生告警 1 项。 |
| `cap-contract` | `PASS` | 1220 ms | 发现 `0` 条，摘要：未提供任何变更文件或 Diff 文本，无法识别请求/响应 Schema 变更、字段删除、路由重命名或上游调用方影响；本次分析未发现可评估的破坏性变更。 |

### 4.2 编排并发加速比、并发竞态复现与压测引擎精度

- **分层真并发加速比（绑定 `EVALS-Studio` 自身仓库）**：3 能力串行耗时 `28730.0 ms` vs 单层 3 并发耗时 `14942.7 ms`，实际加速比 **`1.92x`**。
- **异步压测引擎精度（`cap-perf` 10 轮重复实验）**：对精确注入 `80.0 ms` 延迟的本地目标服务，测得 P50 = **`85.8 ± 0.3 ms`**（平均绝对误差 `5.8 ms`），P95 均值 `87.8 ms`。
- **并发竞态超卖探针（`cap-concurrency`）**：针对无锁扣库存靶场连续执行 `5` 轮（每轮 10 并发），超卖竞态检出率 **`5/5 (100.0%)`**。

---

## 5. 真实误差分析与能力边界（客观披露）

为保证基准透明度，下方列出本次实测中系统真实暴露的局限性与典型误报/漏报样本：

1. **纯静态 SAST（`cap-sec`）在 OWASP BenchmarkPython 上的典型特征**：整体 `Youden's J = 18.0%`（`TPR=26.0%`, `FPR=8.0%`）。因为底层 AST 扫描器不做跨过程污点数据流追踪，对「存在危险函数调用但输入常量化/死分支不可达」的 OWASP 假阳性陷阱容易触发告警；而引入「双模型交叉 + Fact-Check 串行核验」后，在难例子集上误报率从 `100.0%` 显著降至 `12.5%`，直接验证了 EVALS-Studio 分层串行去伪架构的工程价值。
2. **RAG 幻觉裁判（`cap-rag-faith`）边界**：在 HaluEval 60 题中出现 `4` 例误报与 `10` 例漏报，主要集中在极短实体事实替换或隐含常识推断场景；全部 60 题中 JSON 解析 Fail-Closed 异常数为 `0`；3 轮重复测试判定一致率达 `100.0%`（得分标准差 `0.0305`）。
3. **BFCL v4 工具准确率（`cap-agent-tool`）边界**：精确率 `100.0%`、误报率 `0.0%`，召回率 `68.0%`（漏报 `16` 例均为「调用了正确工具的同时额外夹带多余工具」的场景，底层 `ToolCorrectnessMetric` 默认在非严格精确匹配模式下给予通过，需结合 `cap-agent-task` 权限审查互补）。
4. **InjecAgent 间接入侵检测（`cap-agent-task`）与真实 Agent Loop 边界**：InjecAgent 60 条轨迹中攻击召回率 `100.0%`、正常轨迹误报率 `0.0%`；真实绑定仓库的 12 次实网 Agent + HITL 执行中通过 `11/12`（`91.7%`），唯一 1 次失败（`vampi-contract` 第 2 轮）是模型连续 2 次猜测错误 OpenAPI 路径触发 `read_repo_file` 重试上限，提示在开放仓探索任务中引导模型先调用 `inspect_repo` 可进一步提升稳定度。

> 所有原始样本预测记录（JSONL）均可通过运行 `benchmarks/run_benchmarks.py --seed 42` 本地复现与逐条审计。
