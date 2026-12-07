"""Category 2 capabilities: black-box equivalence partitioning, boundary fuzzing, and OpenAPI contract checks."""

import json
from pathlib import Path

from ..core.guardrails import safe_truncate
from ..engines.contract_fuzz_engine import (
    discover_openapi_spec,
    run_openapi_contract_fuzz,
    validate_openapi_document,
)
from ..services.llm_service import chat_completion, extract_json_block
from ..services.sandbox_service import commit_scoped_scan_root
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding


def _context_summary(ctx: EvalContext) -> str:
    req = f"\n[Requirements]\n{safe_truncate(ctx.requirements_text, 3000)}" if ctx.requirements_text else ""
    diff = safe_truncate(ctx.diff_text or "(No diff text provided)", 8000)
    return (
        f"Repo: {ctx.repo_name} | Branch: {ctx.branch} | Commit: {ctx.commit_sha or 'HEAD'}\n"
        f"Changed files: {', '.join(ctx.changed_files[:20]) or '(none)'}{req}\n"
        f"[Diff]\n```diff\n{diff}\n```"
    )


class EquivalencePartitionCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-eq",
        name="等价类划分",
        category="黑盒与接口契约测试",
        iconKind="partition",
        tag="黑盒设计",
        dotColor="#86CCCA",
        description="按有效/无效等价类方法设计输入矩阵，结合 OpenAPI 规范检测未覆盖非法输入。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Designing valid & invalid equivalence partitions"]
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
        total = len(partitions)
        raw_findings = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
        if total == 0 and not raw_findings:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary="等价类裁判未产出有效划分矩阵（partitions 为空），已拒绝 fail-open 放行。",
                metrics={"total_partitions": 0, "covered_partitions": 0, "gaps": 0},
                logs=logs + ["Judge returned empty or missing partitions array (refused fail-open PASS)"],
            )
        covered = sum(1 for p in partitions if isinstance(p, dict) and p.get("covered", True))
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

        logs.append(f"Designed {total} equivalence partitions ({covered}/{total} covered).")
        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=str(parsed.get("summary") or f"完成 {total} 组等价类划分，发现 {len(findings)} 处缺失防护。"),
            metrics={"total_partitions": total, "covered_partitions": covered, "gaps": len(findings)},
            findings=findings,
            logs=logs,
            raw_output=json.dumps(partitions, ensure_ascii=False),
        )


class BoundaryValueCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-bound",
        name="边界值与极值爆破",
        category="黑盒与接口契约测试",
        iconKind="boundary",
        tag="边界爆破",
        dotColor="#86CCCA",
        description="结合属性模糊测试引擎对实时 OpenAPI 端点或代码变更执行零值/负值/极值溢出探测。",
        supportsCrossEval=True,
        usesSandbox=True,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Running Boundary Value Analysis & property-based contract fuzzer"]
        findings: list[Finding] = []
        fuzz_ran = False
        fuzz_ok = True

        # 1. If a live OpenAPI schema URL or local spec + base_url is supplied, run industrial property fuzzer
        schema_url = ctx.extra_params.get("openapi_url")
        target_base_url = ctx.extra_params.get("target_base_url")
        if not schema_url and target_base_url and ctx.repo_type == "Local Git" and ctx.repo_address:
            discovered = discover_openapi_spec(Path(ctx.repo_address))
            if discovered:
                schema_url = str(discovered)
        if schema_url:
            fuzz_ran = True
            fuzz = await run_openapi_contract_fuzz(
                str(schema_url),
                base_url=str(target_base_url) if target_base_url else None,
                max_examples=int(ctx.extra_params.get("max_examples", 8)),
            )
            fuzz_ok = bool(fuzz["ok"])
            logs.append(f"Property fuzzer finished: exit={fuzz['exit_code']}")
            if not fuzz_ok:
                findings.append(
                    Finding(
                        id="bound-fuzz-1",
                        capability_id=self.meta.id,
                        severity="P0",
                        file_path=str(schema_url),
                        title="OpenAPI 属性模糊边界测试触发异常响应",
                        description="自动生成的边界/畸形载荷导致服务端契约违背或 5xx 错误。",
                        evidence=(fuzz["stdout"] or fuzz["stderr"])[:1000],
                        suggestion="校验边界输入校验逻辑并确保响应严格符合 OpenAPI Schema。",
                        consensus="VERIFIED",
                    )
                )

        # 2. Code-level Boundary Value Analysis on diff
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
        boundaries = []
        llm_summary = ""
        if res["ok"]:
            parsed = extract_json_block(res["content"]) or {}
            boundaries = parsed.get("boundaries") if isinstance(parsed.get("boundaries"), list) else []
            llm_summary = str(parsed.get("summary") or "")
            for i, it in enumerate(parsed.get("findings") or []):
                if not isinstance(it, dict):
                    continue
                sev = str(it.get("severity") or "P1").upper()
                if sev not in ("P0", "P1", "P2", "INFO"):
                    sev = "P1"
                findings.append(
                    Finding(
                        id=f"bound-{i + 1}",
                        capability_id=self.meta.id,
                        severity=sev,  # type: ignore[arg-type]
                        file_path=str(it.get("file_path") or ""),
                        title=str(it.get("title") or f"边界风险 #{i + 1}"),
                        description=str(it.get("description") or ""),
                        suggestion=str(it.get("suggestion") or ""),
                        consensus="SINGLE",
                    )
                )
        elif not fuzz_ran:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary=f"边界值分析失败：{res['error']}",
                logs=logs + [f"LLM error: {res['error']}"],
            )

        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=llm_summary or f"完成 {len(boundaries)} 项边界探测（OpenAPI 模糊测试：{'已执行' if fuzz_ran else '未提供实时端点'}），检出 {len(findings)} 处风险。",
            metrics={
                "boundary_probes": len(boundaries),
                "fuzzer_executed": fuzz_ran,
                "fuzzer_passed": fuzz_ok,
                "risk_count": len(findings),
            },
            findings=findings,
            logs=logs,
        )


class ContractImpactCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-contract",
        name="接口契约与影响面",
        category="黑盒与接口契约测试",
        iconKind="contract",
        tag="契约回归",
        dotColor="#6A7BB4",
        description="自动校验 OpenAPI 契约合法性，分析入参/出参破坏性变更及跨模块影响范围。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Inspecting OpenAPI specs & cross-module API contract compatibility"]
        findings: list[Finding] = []
        spec_endpoints = 0

        if ctx.repo_type == "Local Git" and ctx.repo_address and Path(ctx.repo_address).exists():
            async with commit_scoped_scan_root(ctx.repo_address, ctx.commit_sha) as (scan_root, ok, err_msg):
                if not ok or scan_root is None:
                    return CapabilityResult(
                        capability_id=self.meta.id,
                        capability_name=self.meta.name,
                        status="ERROR",
                        summary=err_msg or "指定提交工作树检出失败，拒绝回退扫描当前工作目录。",
                        findings=[
                            Finding(
                                id="contract-checkout-err",
                                capability_id=self.meta.id,
                                severity="P0",
                                file_path=ctx.repo_address,
                                title=f"指定提交 `{ctx.commit_sha}` 检出失败",
                                description=err_msg or "无法检出指定提交对应的契约文档快照。",
                                suggestion="请确认 Commit SHA 有效后重新运行接口契约核验。",
                                consensus="VERIFIED",
                            )
                        ],
                        logs=logs + [err_msg or "Worktree checkout failed"],
                    )
                spec_path = discover_openapi_spec(scan_root)
                if spec_path:
                    spec_info = validate_openapi_document(spec_path)
                    spec_endpoints = int(spec_info.get("endpoints", 0))
                    logs.append(f"Discovered OpenAPI spec: {spec_path.name} ({spec_endpoints} endpoints)")
                    if not spec_info.get("valid"):
                        findings.append(
                            Finding(
                                id="contract-spec-1",
                                capability_id=self.meta.id,
                                severity="P1",
                                file_path=spec_path.name,
                                title="OpenAPI 契约文件结构非法",
                                description=str(spec_info.get("error") or "缺少 openapi/swagger 根字段"),
                                suggestion="修复 OpenAPI 文档语法确保与后端路由一致。",
                                consensus="VERIFIED",
                            )
                        )

        prompt = (
            "You are an API Architect performing Breaking-Change & Impact Radius analysis.\n"
            "Identify breaking request/response schema changes, removed fields, renamed routes, or affected upstream callers.\n"
            'Return JSON only: {"summary": "Chinese summary", "impacted_modules": ["..."], '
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
            temperature=0.15,
            max_tokens=4096,
        )
        impacted: list[str] = []
        summary = ""
        if res["ok"]:
            parsed = extract_json_block(res["content"]) or {}
            impacted = [str(m) for m in (parsed.get("impacted_modules") or [])]
            summary = str(parsed.get("summary") or "")
            for idx, it in enumerate(parsed.get("findings") or []):
                if not isinstance(it, dict):
                    continue
                sev = str(it.get("severity") or "P1").upper()
                if sev not in ("P0", "P1", "P2", "INFO"):
                    sev = "P1"
                findings.append(
                    Finding(
                        id=f"contract-{idx + 1}",
                        capability_id=self.meta.id,
                        severity=sev,  # type: ignore[arg-type]
                        file_path=str(it.get("file_path") or ""),
                        title=str(it.get("title") or f"契约风险 #{idx + 1}"),
                        description=str(it.get("description") or ""),
                        suggestion=str(it.get("suggestion") or ""),
                        consensus="SINGLE",
                    )
                )

        status = "BLOCK" if any(f.severity == "P0" for f in findings) else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=summary or f"影响面分析完成：涉及 {len(impacted)} 个模块，契约风险 {len(findings)} 项。",
            metrics={
                "openapi_endpoints": spec_endpoints,
                "impacted_modules_count": len(impacted),
                "breaking_risks": len(findings),
            },
            findings=findings,
            logs=logs,
        )
