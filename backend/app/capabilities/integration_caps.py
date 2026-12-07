"""Category 3 capabilities: HTTP+SQL persistence checks, multi-step business scenarios, and concurrency probes."""

import asyncio
import json
from typing import Any

import httpx

from ..core.guardrails import safe_truncate, validate_outbound_url
from ..engines.perf_engine import run_http_perf_baseline
from ..engines.suite_runner_engine import get_runner_binary, run_yaml_integration_suite
from ..services.llm_service import chat_completion, extract_json_block
from ..services.sandbox_service import is_docker_available
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding


def _context_summary(ctx: EvalContext) -> str:
    req = f"\n[Requirements]\n{safe_truncate(ctx.requirements_text, 3000)}" if ctx.requirements_text else ""
    diff = safe_truncate(ctx.diff_text or "(No diff text provided)", 8000)
    return (
        f"Repo: {ctx.repo_name} | Branch: {ctx.branch} | Commit: {ctx.commit_sha or 'HEAD'}\n"
        f"Changed files: {', '.join(ctx.changed_files[:20]) or '(none)'}{req}\n"
        f"[Diff]\n```diff\n{diff}\n```"
    )


class HttpSqlIntegrationCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-sql",
        name="HTTP + SQL 落库校验",
        category="集成与系统并发测试",
        iconKind="db",
        tag="集成执行",
        dotColor="#86CCCA",
        description="调用多协议集成测试执行器真实运行 HTTP + SQL 断言套件，校验事务与落库一致性。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        docker_ready = is_docker_available()
        binary_ready = get_runner_binary() is not None
        logs = [f"Starting HTTP+SQL integration runner (binary_ready={binary_ready}, docker={docker_ready})"]

        explicit_suite = ctx.extra_params.get("suite")
        if explicit_suite is None:
            explicit_suite = ctx.extra_params.get("integration_suite")
        explicit_suite_provided = isinstance(explicit_suite, dict)
        suite: dict[str, Any] | None = explicit_suite if explicit_suite_provided else None
        raw_findings: list[Any] = []
        llm_summary = ""

        if suite is None:
            prompt = (
                "Generate a compact declarative SQLite integration verification suite with 2 to 3 concrete testcases modeling the state/constraints of this diff.\n"
                "Ensure every SQL statement is valid SQLite syntax (CREATE TABLE, INSERT, UPDATE, SELECT).\n"
                'Return ONLY a raw JSON object with exact keys:\n'
                '{"summary": "Chinese summary", "testcases": [{"name": "case name", '
                '"steps": [{"type": "sql", "query": "CREATE TABLE ...; INSERT ...;"}, '
                '{"type": "sql", "query": "SELECT ...", "expect_row_count": 1}]}], '
                '"findings": [{"severity": "P0|P1|P2", "file_path": "...", "title": "...", "description": "...", "suggestion": "..."}]}\n\n'
                f"{_context_summary(ctx)}"
            )
            res = await chat_completion(
                model_name=ctx.primary_model.name,
                provider=ctx.primary_model.provider,
                api_key=ctx.primary_model.api_key,
                base_url=ctx.primary_model.base_url,
                messages=[
                    {"role": "system", "content": "Output valid JSON only with key `testcases` containing 2-3 executable SQLite testcases."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.15,
                max_tokens=4096,
            )
            if not res["ok"]:
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status="ERROR",
                    summary=f"集成测试套件生成失败：{res['error']}",
                    logs=logs + [f"LLM error: {res['error']}"],
                )
            parsed = extract_json_block(res["content"]) or {}
            tcs = parsed.get("testcases") or parsed.get("cases") or parsed.get("tests") or []
            suite = {"name": f"{ctx.repo_name}-integration", "testcases": tcs if isinstance(tcs, list) else []}
            raw_findings = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
            llm_summary = str(parsed.get("summary") or "")
        else:
            llm_summary = "执行传入的多协议声明式集成套件。"

        exec_report = await run_yaml_integration_suite(
            suite,
            base_url=ctx.extra_params.get("target_base_url"),
        )
        logs.append(
            f"Runner [{exec_report.get('engine')}]: {exec_report['passed']}/{exec_report['total']} passed ({exec_report['failed']} failed)"
        )

        findings: list[Finding] = [
            Finding(
                id=f"sql-llm-{i + 1}",
                capability_id=self.meta.id,
                severity=str(it.get("severity") or "P1").upper() if str(it.get("severity") or "P1").upper() in ("P0", "P1", "P2", "INFO") else "P1",  # type: ignore[arg-type]
                file_path=str(it.get("file_path") or ""),
                title=str(it.get("title") or f"落库一致性隐患 #{i + 1}"),
                description=str(it.get("description") or ""),
                suggestion=str(it.get("suggestion") or ""),
                consensus="SINGLE",
            )
            for i, it in enumerate(raw_findings)
            if isinstance(it, dict)
        ]

        for idx, c in enumerate(exec_report["cases"]):
            if not c["passed"]:
                findings.append(
                    Finding(
                        id=f"sql-exec-{idx + 1}",
                        capability_id=self.meta.id,
                        severity="P0",
                        file_path="(suite-runner)",
                        title=f"集成断言失败：{c['name']}",
                        description="; ".join(c["logs"]),
                        evidence="\n".join(c["logs"]),
                        suggestion="检查对应 SQL 约束、事务锁顺序或接口响应契约。",
                        consensus="VERIFIED",
                    )
                )

        if exec_report["total"] == 0 and explicit_suite_provided:
            findings.append(
                Finding(
                    id="sql-empty-suite",
                    capability_id=self.meta.id,
                    severity="P0",
                    file_path="(suite-runner)",
                    title="集成测试套件为空（0 条可执行用例）",
                    description="传入的集成测试套件未包含任何可执行 testcase，按 fail-closed 拒绝放行。",
                    suggestion="在 suite.testcases 中至少配置 1 条有效 HTTP/SQL 用例。",
                    consensus="VERIFIED",
                )
            )

        if exec_report["failed"] > 0 or any(f.severity == "P0" for f in findings):
            status = "BLOCK"
        elif findings:
            status = "WARN"
        elif exec_report["total"] == 0:
            status = "SKIPPED"
        else:
            status = "PASS"
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=(
                f"集成执行器跑完 {exec_report['total']} 项断言：通过 {exec_report['passed']}，失败 {exec_report['failed']}。"
                + (f" {llm_summary}" if llm_summary else "")
            ),
            metrics={
                "cases_total": exec_report["total"],
                "cases_passed": exec_report["passed"],
                "cases_failed": exec_report["failed"],
                "runner_engine": exec_report.get("engine", "evals-runner"),
                "binary_ready": binary_ready,
                "docker_available": docker_ready,
            },
            findings=findings,
            logs=logs,
            raw_output=json.dumps(exec_report, ensure_ascii=False),
        )


class BusinessScenarioCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-scenario",
        name="多步业务场景链路",
        category="集成与系统并发测试",
        iconKind="flow",
        tag="场景法",
        dotColor="#86CCCA",
        description="按场景法（基本流/备选流/异常流）串联多步状态机与接口链路并由集成引擎验证。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Designing & verifying end-to-end business scenarios (main, alternative, exception flows)"]
        prompt = (
            "You are a Staff System Test Engineer applying Scenario Testing (Main Flow, Alternative Flow, Exception/Rollback Flow).\n"
            "Identify multi-step state machine transitions and generate executable SQLite state-transition verification cases.\n"
            'Return JSON only: {"summary": "Chinese summary", "scenarios": [{"flow": "main|alt|exception", "name": "...", "steps_desc": "..."}], '
            '"testcases": [{"name": "scenario case", "steps": [{"type": "sql", "query": "..."}]}], '
            '"findings": [{"severity": "P0|P1|P2", "file_path": "...", "title": "...", "description": "...", "suggestion": "..."}]}\n\n'
            f"{_context_summary(ctx)}"
        )
        res = await chat_completion(
            model_name=ctx.primary_model.name,
            provider=ctx.primary_model.provider,
            api_key=ctx.primary_model.api_key,
            base_url=ctx.primary_model.base_url,
            messages=[
                {"role": "system", "content": "Output valid JSON only. Use concise Chinese."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=4096,
        )
        if not res["ok"]:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary=f"业务场景链路分析失败：{res['error']}",
                logs=logs + [f"Error: {res['error']}"],
            )

        parsed = extract_json_block(res["content"]) or {}
        scenarios = parsed.get("scenarios") if isinstance(parsed.get("scenarios"), list) else []
        tcs = parsed.get("testcases") if isinstance(parsed.get("testcases"), list) else []
        exec_report = await run_yaml_integration_suite({"name": "scenario-suite", "testcases": tcs}) if tcs else {"total": 0, "passed": 0, "failed": 0, "cases": []}

        findings: list[Finding] = []
        for idx, it in enumerate(parsed.get("findings") or []):
            if not isinstance(it, dict):
                continue
            sev = str(it.get("severity") or "P1").upper()
            if sev not in ("P0", "P1", "P2", "INFO"):
                sev = "P1"
            findings.append(
                Finding(
                    id=f"scen-{idx + 1}",
                    capability_id=self.meta.id,
                    severity=sev,  # type: ignore[arg-type]
                    file_path=str(it.get("file_path") or ""),
                    title=str(it.get("title") or f"场景流转缺陷 #{idx + 1}"),
                    description=str(it.get("description") or ""),
                    suggestion=str(it.get("suggestion") or ""),
                    consensus="SINGLE",
                )
            )

        status = (
            "BLOCK"
            if exec_report["failed"] > 0 or any(f.severity == "P0" for f in findings)
            else ("WARN" if findings else ("SKIPPED" if not scenarios and exec_report["total"] == 0 else "PASS"))
        )
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=str(parsed.get("summary") or f"设计 {len(scenarios)} 条业务场景流，执行断言 {exec_report['passed']}/{exec_report['total']}。"),
            metrics={
                "scenarios_count": len(scenarios),
                "cases_passed": exec_report["passed"],
                "cases_failed": exec_report["failed"],
            },
            findings=findings,
            logs=logs,
        )


class ConcurrencyIdempotencyCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-concurrency",
        name="并发竞态与幂等探针",
        category="集成与系统并发测试",
        iconKind="bolt",
        tag="并发幂等",
        dotColor="#F59E0B",
        description="检测高并发死锁、超卖竞态、重复回调幂等失效与锁顺序冲突。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Analyzing concurrency race conditions, lock ordering, and idempotency guards"]
        findings: list[Finding] = []
        probe_metrics: dict[str, Any] = {}

        # 1. Live concurrent HTTP burst probe when `extra_params.concurrency_target` is provided
        target_cfg = ctx.extra_params.get("concurrency_target")
        if isinstance(target_cfg, dict) and target_cfg.get("url"):
            try:
                probe_url = validate_outbound_url(str(target_cfg["url"]))
            except ValueError as exc:
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status="BLOCK",
                    summary=f"并发探针目标地址被安全护栏拦截：{exc}",
                    logs=logs + [str(exc)],
                )
            method = str(target_cfg.get("method") or "POST").upper()
            workers = max(2, min(50, int(target_cfg.get("workers") or 10)))
            expect_max_success = int(target_cfg.get("expect_max_success") or 1)
            payload_json = target_cfg.get("json")
            headers = target_cfg.get("headers") if isinstance(target_cfg.get("headers"), dict) else {}

            async def _fire(client: httpx.AsyncClient) -> int:
                try:
                    resp = await client.request(method, probe_url, json=payload_json, headers=headers)
                    return resp.status_code
                except Exception:
                    return 0

            async with httpx.AsyncClient(timeout=15.0) as client:
                statuses = await asyncio.gather(*[_fire(client) for _ in range(workers)])
            success_count = sum(1 for code in statuses if 200 <= code < 300)
            error_5xx = sum(1 for code in statuses if code >= 500)
            connection_errors = sum(1 for code in statuses if code == 0)
            probe_metrics = {
                "workers": workers,
                "success_2xx": success_count,
                "error_5xx": error_5xx,
                "connection_errors": connection_errors,
                "expect_max_success": expect_max_success,
            }
            logs.append(
                f"Live HTTP burst probe {method} {probe_url} (workers={workers}): "
                f"2xx={success_count}, 5xx={error_5xx}, conn_err={connection_errors}, expect_max_success={expect_max_success}"
            )
            if connection_errors > 0:
                findings.append(
                    Finding(
                        id="conc-live-conn-err",
                        capability_id=self.meta.id,
                        severity="P0" if connection_errors == workers else "P1",
                        file_path=probe_url,
                        title=f"并发探针出现 {connection_errors}/{workers} 次网络连接失败",
                        description="目标服务不可达、未监听端口或在并发冲击下拒绝连接，无法签发并发安全通过。",
                        evidence=f"status_codes={statuses}",
                        suggestion="确认目标服务已正常监听并检查连接上限与超时配置。",
                        consensus="VERIFIED",
                    )
                )
            if success_count > expect_max_success:
                findings.append(
                    Finding(
                        id="conc-live-race",
                        capability_id=self.meta.id,
                        severity="P0",
                        file_path=probe_url,
                        title=f"检测到真实并发竞态/幂等失效（{workers} 并发下 {success_count} 次成功，上限 {expect_max_success}）",
                        description="高并发同时触发状态扣减或非幂等写操作，缺少数据库行锁、乐观锁版本号或幂等键约束。",
                        evidence=f"status_codes={statuses}",
                        suggestion="对共享库存/余额扣减使用原子条件更新（UPDATE ... WHERE stock >= 1）或唯一幂等键约束。",
                        consensus="VERIFIED",
                    )
                )
            elif error_5xx > 0:
                findings.append(
                    Finding(
                        id="conc-live-5xx",
                        capability_id=self.meta.id,
                        severity="P1",
                        file_path=probe_url,
                        title=f"并发冲击触发 {error_5xx} 次服务端 5xx 异常",
                        description="并发请求下出现未捕获锁冲突或连接池异常。",
                        evidence=f"status_codes={statuses}",
                        suggestion="补充并发异常兜底、重试退避或连接池上限保护。",
                        consensus="VERIFIED",
                    )
                )
            if not ctx.diff_text.strip():
                status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status=status,  # type: ignore[arg-type]
                    summary=(
                        f"并发竞态实测完成（{workers} 并发）：2xx 成功 {success_count} 次（允许上限 {expect_max_success}），"
                        f"连接失败 {connection_errors} 次，检出 {len(findings)} 项实证缺陷。"
                    ),
                    metrics={"concurrency_risks": len(findings), **probe_metrics},
                    findings=findings,
                    logs=logs,
                )

        prompt = (
            "You are a Distributed Systems & Concurrency QA Engineer.\n"
            "Inspect the diff for race conditions (TOCTOU), deadlock lock-ordering conflicts, missing idempotency keys, "
            "duplicate webhook retries, or missing optimistic/pessimistic locks.\n"
            'Return JSON only: {"summary": "Chinese summary", "risk_areas": ["..."], '
            '"findings": [{"severity": "P0|P1|P2", "file_path": "...", "title": "...", "description": "...", "evidence": "...", "suggestion": "..."}]}\n\n'
            f"{_context_summary(ctx)}"
        )
        res = await chat_completion(
            model_name=ctx.primary_model.name,
            provider=ctx.primary_model.provider,
            api_key=ctx.primary_model.api_key,
            base_url=ctx.primary_model.base_url,
            messages=[
                {"role": "system", "content": "Output valid JSON only. Use concise Chinese."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.15,
            max_tokens=4096,
        )
        if not res["ok"]:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary=f"并发竞态探测失败：{res['error']}",
                logs=logs + [f"Error: {res['error']}"],
            )

        parsed = extract_json_block(res["content"]) or {}
        for idx, it in enumerate(parsed.get("findings") or []):
            if not isinstance(it, dict):
                continue
            sev = str(it.get("severity") or "P1").upper()
            if sev not in ("P0", "P1", "P2", "INFO"):
                sev = "P1"
            findings.append(
                Finding(
                    id=f"conc-{idx + 1}",
                    capability_id=self.meta.id,
                    severity=sev,  # type: ignore[arg-type]
                    file_path=str(it.get("file_path") or ""),
                    title=str(it.get("title") or f"并发竞态隐患 #{idx + 1}"),
                    description=str(it.get("description") or ""),
                    evidence=str(it.get("evidence") or ""),
                    suggestion=str(it.get("suggestion") or ""),
                    consensus="SINGLE",
                )
            )

        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=str(parsed.get("summary") or f"并发与幂等性审查完成，识别 {len(findings)} 处竞态隐患。"),
            metrics={"concurrency_risks": len(findings), **probe_metrics},
            findings=findings,
            logs=logs,
        )


class PerformanceBaselineCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-perf",
        name="接口延迟与负载基线",
        category="集成与系统并发测试",
        iconKind="bolt",
        tag="性能压测",
        dotColor="#F59E0B",
        description="异步并发压测目标接口，量化 QPS/RPS、P50/P95/P99 延迟分布与 SLA 门禁达标情况。",
        supportsCrossEval=False,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Initializing async HTTP performance baseline probe"]
        perf_cfg: dict[str, Any] = ctx.extra_params.get("perf") or {}
        target_url = str(perf_cfg.get("url") or ctx.extra_params.get("target_url") or "").strip()

        if not target_url:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="WARN",
                summary=(
                    "未配置压测目标地址（extraParams.perf.url），跳过实时负载探测。"
                    "请在运行配置中提供可访问的接口 URL 及 SLA 阈值（max_p95_ms / max_error_rate_pct）。"
                ),
                metrics={"total_requests": 0, "rps": 0.0, "p95_ms": 0.0, "error_rate_pct": 0.0},
                logs=logs + ["Skipped: no extraParams.perf.url configured"],
            )

        method = str(perf_cfg.get("method") or "GET").upper()
        concurrency = int(perf_cfg.get("concurrency") or 5)
        total_requests = int(perf_cfg.get("total_requests") or 25)
        max_p95_ms = float(perf_cfg.get("max_p95_ms") or 500.0)
        max_error_rate_pct = float(perf_cfg.get("max_error_rate_pct") or 1.0)
        min_rps = float(perf_cfg.get("min_rps") or 0.0)

        logs.append(f"Benchmarking {method} {target_url} (concurrency={concurrency}, requests={total_requests})")
        res = await run_http_perf_baseline(
            url=target_url,
            method=method,
            headers=perf_cfg.get("headers"),
            json_body=perf_cfg.get("json_body"),
            concurrency=concurrency,
            total_requests=total_requests,
        )

        findings: list[Finding] = []
        if res["error_rate_pct"] > max_error_rate_pct:
            findings.append(
                Finding(
                    id="perf-err-rate",
                    capability_id=self.meta.id,
                    severity="P0",
                    file_path=target_url,
                    title=f"接口错误率超标：{res['error_rate_pct']}% > SLA {max_error_rate_pct}%",
                    description=f"总请求 {res['total_requests']} 次，失败 {res['failed']} 次，状态分布 {res['status_counts']}。",
                    evidence="; ".join(res["sample_errors"]) or str(res["status_counts"]),
                    suggestion="排查服务端 5xx 报错、连接池耗尽或下游超时瓶颈。",
                    consensus="VERIFIED",
                )
            )

        if res["p95_ms"] > max_p95_ms:
            findings.append(
                Finding(
                    id="perf-p95-sla",
                    capability_id=self.meta.id,
                    severity="P0" if res["p95_ms"] > max_p95_ms * 2 else "P1",
                    file_path=target_url,
                    title=f"P95 延迟超标：{res['p95_ms']}ms > SLA {max_p95_ms}ms",
                    description=(
                        f"延迟分布：min={res['min_ms']}ms, avg={res['avg_ms']}ms, "
                        f"P50={res['p50_ms']}ms, P90={res['p90_ms']}ms, P95={res['p95_ms']}ms, "
                        f"P99={res['p99_ms']}ms, max={res['max_ms']}ms。"
                    ),
                    suggestion="检查慢 SQL、同步阻塞 I/O 或缺少缓存的热点路径。",
                    consensus="VERIFIED",
                )
            )

        if min_rps > 0 and res["rps"] < min_rps:
            findings.append(
                Finding(
                    id="perf-rps-sla",
                    capability_id=self.meta.id,
                    severity="P1",
                    file_path=target_url,
                    title=f"吞吐量低于基线：{res['rps']} RPS < {min_rps} RPS",
                    description=f"当前并发 {concurrency} 下实测吞吐为 {res['rps']} req/s。",
                    suggestion="评估异步化改造、数据库连接池扩容或热点计算优化。",
                    consensus="VERIFIED",
                )
            )

        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        logs.append(
            f"Completed {res['total_requests']} reqs in {res['wall_sec']}s: "
            f"RPS={res['rps']}, P50={res['p50_ms']}ms, P95={res['p95_ms']}ms, P99={res['p99_ms']}ms, err={res['error_rate_pct']}%"
        )
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=(
                f"性能基线完成（{method} {target_url}）：RPS {res['rps']}，"
                f"P50 {res['p50_ms']}ms / P95 {res['p95_ms']}ms / P99 {res['p99_ms']}ms，"
                f"错误率 {res['error_rate_pct']}%。"
            ),
            metrics={
                "total_requests": res["total_requests"],
                "concurrency": res["concurrency"],
                "rps": res["rps"],
                "min_ms": res["min_ms"],
                "avg_ms": res["avg_ms"],
                "p50_ms": res["p50_ms"],
                "p90_ms": res["p90_ms"],
                "p95_ms": res["p95_ms"],
                "p99_ms": res["p99_ms"],
                "max_ms": res["max_ms"],
                "error_rate_pct": res["error_rate_pct"],
            },
            findings=findings,
            logs=logs,
        )
