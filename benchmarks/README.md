# EVALS-Studio 实测基准套件（Benchmarks）

本目录提供一套**完全公开、客观、一键可复现**的基准评测套件，所有测试数据均直接拉取自外部权威开源项目并锁定 Commit SHA：

- **OWASP BenchmarkPython v0.1**（`OWASP-Benchmark/BenchmarkPython`）：静态安全扫描 + 静态/单模型/双模型交叉+FactCheck 消融实验；
- **erev0s/VAmPI + EVALS-Studio**：真实绑定代码仓库全链路并发编排、OSV 在线 CVE 审计、OpenAPI 契约检查、异步压测精度与并发竞态实测；
- **RUCAIBox/HaluEval QA**：RAG 防幻觉裁判准确率、单/交叉双裁判对比与 3 轮稳定性（`Pass@1` / `Pass^3`）；
- **UC Berkeley BFCL v4 & UIUC InjecAgent**：Agent 工具调用准确率与间接 Prompt 注入攻防检测；
- **EVALS-Studio 混合路由 + HITL 人机消息队列**：L1 确定性路由、安全护栏与真实绑定仓库的实网 Agent Loop 稳定性测试。

## 一键复现

```bash
# 1. 拉取外部官方数据集与靶场仓库（写入 benchmarks/cache/，不入库）
backend/.venv/Scripts/python.exe benchmarks/fetch_datasets.py

# 2. 按固定随机种子 seed=42 运行全量 5 条赛道并生成报告
backend/.venv/Scripts/python.exe -u benchmarks/run_benchmarks.py --seed 42
```

> **关于静态安全污点引擎（Opengrep，可选）**：如希望完整复现 OWASP BenchmarkPython 的双引擎污点分数（`TPR 53.0% / Youden J 30.0%`），可将官方开源 [Opengrep](https://github.com/opengrep/opengrep/releases) 二进制与 [opengrep-rules](https://github.com/opengrep/opengrep-rules) 的 `python/` 安全规则放至 `backend/bin/opengrep/` 与 `backend/bin/opengrep-rules/`（不安装时系统自动优雅降级为 Bandit 静态扫描）。

完整实测数据、95% Wilson 置信区间与误差分析见 [`docs/benchmarks.md`](../docs/benchmarks.md)。
