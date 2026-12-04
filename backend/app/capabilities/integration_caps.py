"""Traditional software integration & black-box testing capabilities."""

import json
from typing import Any

from ..core.guardrails import safe_truncate
from ..services.llm_service import chat_completion, extract_json_block
from ..services.sandbox_service import execute_declarative_suite, is_docker_available
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding


def _context_summary(ctx: EvalContext) -> str:
    req = f"\n[Requirements]\n{safe_truncate(ctx.requirements_text, 3000)}" if ctx.requirements_text else ""
    diff = safe_truncate(ctx.diff_text or "(No diff text provided)", 9000)
    return (
        f"Repo: {ctx.repo_name} | Branch: {ctx.branch} | Commit: {ctx.commit_sha or 'HEAD'}\n"
        f"Changed files: {', '.join(ctx.changed_files[:20]) or '(none)'}{req}\n"
        f"[Diff]\n```diff\n{diff}\n```"
    )


class EquivalencePartitionCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-eq",
        name="黑白盒 · 等价类划分",
        category="黑白盒与传统集成",
        iconKind="partition",
        tag="传统 · 同步",
        dotColor="#86CCCA",
        description="按有效/无效等价类方法论针对代码变更设计黑盒测试矩阵并识别缺失防护。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Generating valid & invalid equivalence partition test matrix"]
        prompt = (
            "You are a Staff QA Engineer applying Equivalence Partitioning (valid & invalid classes).\n"
            "Analyze the code diff and requirements, produce concrete test partitions and identify unhandled invalid partitions.\n"
            'Return JSON only: {"summary": "Chinese summary", "partitions": [{"class": "valid|invalid", '
            '"input_case": "...", "expected": "...", "covered": true|false}], '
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
                summary=f"等价类划分执行失败：{res['error']}",
                logs=logs + [f"LLM error: {res['error']}"],
            )

        parsed = extract_json_block(res["content"]) or {}
        partitions = parsed.get("partitions") if isinstance(parsed.get("partitions"), list) else []
        covered = sum(1 for p in partitions if isinstance(p, dict) and p.get("covered", True))
        total = len(partitions)
        raw_findings = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
        findings = [
            Finding(
                id=f"eq-{i + 1}",
                capability_id=self.meta.id,
                severity=str(it.get("severity") or "P1").upper() if str(it.get("severity") or "P1").upper() in ("P0", "P1", "P2", "INFO") else "P1",  # type: ignore[arg-type]
                file_path=str(it.get("file_path") or ""),
                title=str(it.get("title") or f"未覆盖等价类 #{i + 1}"),
                description=str(it.get("description") or ""),
                suggestion=str(it.get("suggestion") or ""),
                consensus="SINGLE",
            )
            for i, it in enumerate(raw_findings)
            if isinstance(it, dict)
        ]

        logs.append(f"Designed {total} equivalence partitions ({covered}/{total} covered in diff).")
        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=str(parsed.get("summary") or f"完成 {total} 组有效/无效等价类划分，发现 {len(findings)} 处缺失防护。"),
            metrics={"total_partitions": total, "covered_partitions": covered, "gaps": len(findings)},
            findings=findings,
            logs=logs,
            raw_output=json.dumps(partitions, ensure_ascii=False),
        )


class BoundaryValueCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-bound",
        name="边界值分析",
        category="黑白盒与传统集成",
        iconKind="boundary",
        tag="传统 · 同步",
        dotColor="#86CCCA",
        description="针对零值、负值、极值溢出、空集合与并发边界自动生成边界探针与缺陷诊断。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Running Boundary Value Analysis (zero, negative, overflow, empty, concurrency)"]
        prompt = (
            "You are a Staff QA Engineer performing Boundary Value Analysis (BVA).\n"
            "Inspect numeric/string/collection/concurrency boundaries in the diff.\n"
            'Return JSON only: {"summary": "Chinese summary", "boundaries": [{"target": "...", "probe_value": "...", "risk": "LOW|HIGH"}], '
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
                summary=f"边界值分析失败：{res['error']}",
                logs=logs + [f"LLM error: {res['error']}"],
            )

        parsed = extract_json_block(res["content"]) or {}
        boundaries = parsed.get("boundaries") if isinstance(parsed.get("boundaries"), list) else []
        raw_findings = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
        findings = [
            Finding(
                id=f"bound-{i + 1}",
                capability_id=self.meta.id,
                severity=str(it.get("severity") or "P1").upper() if str(it.get("severity") or "P1").upper() in ("P0", "P1", "P2", "INFO") else "P1",  # type: ignore[arg-type]
                file_path=str(it.get("file_path") or ""),
                title=str(it.get("title") or f"边界风险 #{i + 1}"),
                description=str(it.get("description") or ""),
                suggestion=str(it.get("suggestion") or ""),
                consensus="SINGLE",
            )
            for i, it in enumerate(raw_findings)
            if isinstance(it, dict)
        ]

        logs.append(f"Evaluated {len(boundaries)} boundary probes; detected {len(findings)} risks.")
        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=str(parsed.get("summary") or f"完成 {len(boundaries)} 项极值与并发边界探测，识别 {len(findings)} 处边界风险。"),
            metrics={"boundary_probes": len(boundaries), "risk_count": len(findings)},
            findings=findings,
            logs=logs,
            raw_output=json.dumps(boundaries, ensure_ascii=False),
        )


class HttpSqlIntegrationCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-sql",
        name="HTTP + SQL 落库校验",
        category="黑白盒与传统集成",
        iconKind="db",
        tag="集成 · 同步",
        dotColor="#86CCCA",
        description="生成声明式 HTTP/SQL 集成断言套件并在隔离沙箱中真实执行，校验事务与落库一致性。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        docker_ready = is_docker_available()
        logs = [f"Starting HTTP + SQL integration suite (docker_available={docker_ready})"]

        # Allow callers to supply an explicit declarative suite, or synthesize one via LLM
        suite: dict[str, Any] | None = ctx.extra_params.get("suite")
        if not suite:
            prompt = (
                "Generate a compact declarative SQLite integration verification suite with 2 to 3 concrete testcases modeling the state/constraints of this diff.\n"
                "Ensure every SQL statement is valid SQLite syntax (CREATE TABLE, INSERT, UPDATE, SELECT).\n"
                'Return ONLY a raw JSON object (no markdown commentary outside JSON) with exact keys:\n'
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
            suite = {"testcases": tcs if isinstance(tcs, list) else []}
            raw_findings = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
            llm_summary = str(parsed.get("summary") or "")
        else:
            raw_findings = []
            llm_summary = "执行自定义 HTTP + SQL 断言套件。"

        exec_report = await execute_declarative_suite(
            suite,
            base_url=ctx.extra_params.get("target_base_url"),
        )
        logs.append(
            f"Runner finished: {exec_report['passed']}/{exec_report['total']} cases passed ({exec_report['failed']} failed)"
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
                        file_path="(sandbox-runner)",
                        title=f"集成断言失败：{c['name']}",
                        description="; ".join(c["logs"]),
                        evidence="\n".join(c["logs"]),
                        suggestion="检查对应 SQL 约束、事务锁顺序或接口响应契约。",
                        consensus="VERIFIED",
                    )
                )

        status = "BLOCK" if exec_report["failed"] > 0 or any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=(
                f"沙箱集成校验执行 {exec_report['total']} 项断言：通过 {exec_report['passed']}，失败 {exec_report['failed']}。"
                + (f" {llm_summary}" if llm_summary else "")
            ),
            metrics={
                "cases_total": exec_report["total"],
                "cases_passed": exec_report["passed"],
                "cases_failed": exec_report["failed"],
                "docker_available": docker_ready,
            },
            findings=findings,
            logs=logs,
            raw_output=json.dumps(exec_report, ensure_ascii=False),
        )
