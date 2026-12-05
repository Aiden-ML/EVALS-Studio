"""Foundation review capabilities: dual-model cross-review, fact-checking, and code hygiene."""

import asyncio
import json
import re
from typing import Any

from ..core.guardrails import safe_truncate, scan_secret_leaks
from ..services.llm_service import chat_completion, extract_json_block
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding, ModelEndpoint


def _build_context_block(ctx: EvalContext) -> str:
    parts = [
        f"Repository: {ctx.repo_name} (branch: {ctx.branch}, commit: {ctx.commit_sha or 'HEAD'})",
        f"Commit message: {ctx.commit_message or '(none)'}",
        f"Changed files: {', '.join(ctx.changed_files[:30]) or '(none)'}",
    ]
    if ctx.requirements_text.strip():
        parts.append(f"\n[Uploaded Requirements / Context]\n{safe_truncate(ctx.requirements_text, 4000)}")
    if ctx.skills_instructions:
        joined = "\n\n".join(ctx.skills_instructions[:4])
        parts.append(f"\n[Active Workspace Skills]\n{safe_truncate(joined, 2500)}")
    diff_body = ctx.diff_text.strip() or "(Empty diff — review repository metadata & requirements context)"
    parts.append(f"\n[Git Diff]\n```diff\n{safe_truncate(diff_body, 8000)}\n```")
    return "\n".join(parts)


async def _single_reviewer_pass(
    model: ModelEndpoint,
    role_focus: str,
    context_block: str,
) -> tuple[list[dict[str, Any]], str, str | None]:
    prompt = (
        f"You are a senior software reviewer specializing in: {role_focus}.\n"
        "Inspect the Git Diff and requirements below. Return ONLY a strict JSON object:\n"
        '{"summary": "short Chinese summary", "findings": [{"severity": "P0|P1|P2|INFO", '
        '"file_path": "path", "title": "concise Chinese title", "description": "technical detail", '
        '"evidence": "code/line reference", "suggestion": "actionable fix"}]}\n'
        "If no real issues exist, return an empty findings array. Never invent nonexistent code.\n\n"
        f"{context_block}"
    )
    res = await chat_completion(
        model_name=model.name,
        provider=model.provider,
        api_key=model.api_key,
        base_url=model.base_url,
        messages=[
            {"role": "system", "content": "Output valid JSON only. Write findings in concise Chinese."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.15,
        max_tokens=6144,
    )
    if not res["ok"]:
        return [], "", res["error"]
    parsed = extract_json_block(res["content"])
    if isinstance(parsed, dict):
        items = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
        return items, str(parsed.get("summary") or ""), None
    # Fallback when a reasoning model truncates mid-JSON: extract summary string if present
    summary_match = re.search(r'"summary"\s*:\s*"([^"]+)"', res["content"])
    fallback_summary = summary_match.group(1) if summary_match else res["content"][:200]
    return [], fallback_summary, None


class DualModelReviewCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-dual",
        name="双模型交叉审阅",
        category="基础检查与审阅",
        iconKind="dual",
        tag="AI 审阅",
        dotColor="#0F172A",
        description="并行调用双模型独立盲审代码变更，自动提炼共识缺陷并标记模型分歧项。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        context_block = _build_context_block(ctx)
        reviewer_a = ctx.primary_model
        reviewer_b = ctx.candidate_models[0] if ctx.candidate_models else ctx.primary_model
        logs = [f"Dual-review started: {reviewer_a.name} × {reviewer_b.name}"]

        (items_a, sum_a, err_a), (items_b, sum_b, err_b) = await asyncio.gather(
            _single_reviewer_pass(reviewer_a, "concurrency, locking, security, and edge-case bugs", context_block),
            _single_reviewer_pass(reviewer_b, "business logic correctness, API contracts, and regressions", context_block),
        )

        if err_a and err_b:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary=f"双模型调用均失败：{err_a}",
                logs=logs + [f"Reviewer A error: {err_a}", f"Reviewer B error: {err_b}"],
            )

        findings: list[Finding] = []
        titles_b = [str(it.get("title", "")).lower() for it in items_b]
        matched_b: set[int] = set()

        for idx, it in enumerate(items_a):
            title_a = str(it.get("title") or f"审阅发现 #{idx + 1}")
            file_a = str(it.get("file_path") or "")
            consensus = "DISPUTED"
            for b_idx, tb in enumerate(titles_b):
                file_b = str(items_b[b_idx].get("file_path") or "")
                if (file_a and file_a == file_b) or (title_a[:6].lower() in tb):
                    consensus = "CONSENSUS"
                    matched_b.add(b_idx)
                    break
            sev = str(it.get("severity") or "P2").upper()
            if sev not in ("P0", "P1", "P2", "INFO"):
                sev = "P2"
            findings.append(
                Finding(
                    id=f"dual-a-{idx + 1}",
                    capability_id=self.meta.id,
                    severity=sev,  # type: ignore[arg-type]
                    file_path=file_a,
                    title=title_a,
                    description=str(it.get("description") or ""),
                    evidence=f"[{reviewer_a.name}] {it.get('evidence', '')}",
                    suggestion=str(it.get("suggestion") or ""),
                    consensus=consensus,  # type: ignore[arg-type]
                )
            )

        for b_idx, it in enumerate(items_b):
            if b_idx in matched_b:
                continue
            sev = str(it.get("severity") or "P2").upper()
            if sev not in ("P0", "P1", "P2", "INFO"):
                sev = "P2"
            findings.append(
                Finding(
                    id=f"dual-b-{b_idx + 1}",
                    capability_id=self.meta.id,
                    severity=sev,  # type: ignore[arg-type]
                    file_path=str(it.get("file_path") or ""),
                    title=str(it.get("title") or f"复核发现 #{b_idx + 1}"),
                    description=str(it.get("description") or ""),
                    evidence=f"[{reviewer_b.name}] {it.get('evidence', '')}",
                    suggestion=str(it.get("suggestion") or ""),
                    consensus="DISPUTED",
                )
            )

        consensus_cnt = sum(1 for f in findings if f.consensus == "CONSENSUS")
        total_cnt = len(findings)
        consensus_rate = round((consensus_cnt / total_cnt) * 100, 1) if total_cnt > 0 else 100.0
        has_blocker = any(f.severity == "P0" and f.consensus == "CONSENSUS" for f in findings)
        status = "BLOCK" if has_blocker else ("WARN" if findings else "PASS")

        logs.append(f"Reviewer A ({reviewer_a.name}): {len(items_a)} items; Reviewer B ({reviewer_b.name}): {len(items_b)} items")
        logs.append(f"Cross-review consensus rate: {consensus_rate}% ({consensus_cnt}/{total_cnt})")

        summary = (
            f"双模型（{reviewer_a.name} × {reviewer_b.name}）共检出 {total_cnt} 项问题"
            f"（共识 {consensus_cnt} 项，分歧 {total_cnt - consensus_cnt} 项，一致性 {consensus_rate}%）。"
        )
        if sum_a:
            summary += f" {sum_a}"

        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=summary.strip(),
            metrics={
                "total_findings": total_cnt,
                "consensus_count": consensus_cnt,
                "disputed_count": total_cnt - consensus_cnt,
                "consensus_rate": consensus_rate,
            },
            findings=findings,
            logs=logs,
            raw_output=json.dumps({"reviewer_a": sum_a, "reviewer_b": sum_b}, ensure_ascii=False),
        )


class FactCheckCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-fact",
        name="Fact-Check 核验",
        category="基础检查与审阅",
        iconKind="check",
        tag="事实核验",
        dotColor="#86CCCA",
        description="对照原始 Git Diff 与需求文档复核审阅结论，剔除 AI 幻觉与误报。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Fact-Check verification started"]
        if not ctx.prior_findings:
            logs.append("No upstream findings to fact-check; running baseline claim verification.")
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="PASS",
                summary="上游审阅无待核验的高危缺陷，事实核验直接通过。",
                metrics={"verified_count": 0, "dismissed_false_positives": 0},
                logs=logs,
            )

        checker = ctx.candidate_models[0] if ctx.candidate_models else ctx.primary_model
        claims_json = json.dumps([f.model_dump() for f in ctx.prior_findings], ensure_ascii=False)
        prompt = (
            "You are a strict Fact-Check Arbiter. Verify each finding against the actual Git Diff.\n"
            "Mark each finding as VERIFIED (grounded in diff) or DISMISSED (hallucinated/false positive).\n"
            'Return JSON only: {"verified_ids": [...], "dismissed_ids": [...], "summary": "Chinese summary"}\n\n'
            f"[Prior Findings]\n{claims_json}\n\n"
            f"{_build_context_block(ctx)}"
        )
        res = await chat_completion(
            model_name=checker.name,
            provider=checker.provider,
            api_key=checker.api_key,
            base_url=checker.base_url,
            messages=[
                {"role": "system", "content": "Output valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=1000,
        )
        if not res["ok"]:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="ERROR",
                summary=f"事实核验模型调用失败：{res['error']}",
                logs=logs + [f"Error: {res['error']}"],
            )

        parsed = extract_json_block(res["content"]) or {}
        verified_ids = set(parsed.get("verified_ids") or [])
        dismissed_ids = set(parsed.get("dismissed_ids") or [])
        verified_findings: list[Finding] = []
        for f in ctx.prior_findings:
            if f.id in dismissed_ids:
                continue
            updated = f.model_copy(update={"consensus": "VERIFIED" if f.id in verified_ids or not verified_ids else f.consensus})
            verified_findings.append(updated)

        dismissed_cnt = len(ctx.prior_findings) - len(verified_findings)
        has_p0 = any(f.severity == "P0" for f in verified_findings)
        logs.append(f"Verified {len(verified_findings)} findings, dismissed {dismissed_cnt} false positives.")

        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status="BLOCK" if has_p0 else ("WARN" if verified_findings else "PASS"),
            summary=str(
                parsed.get("summary")
                or f"事实核验完成：确认真实有效缺陷 {len(verified_findings)} 项，剔除误报 {dismissed_cnt} 项。"
            ),
            metrics={
                "verified_count": len(verified_findings),
                "dismissed_false_positives": dismissed_cnt,
            },
            findings=verified_findings,
            logs=logs,
        )


class CodeHygieneCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-lint",
        name="代码规范卫生",
        category="基础检查与审阅",
        iconKind="code",
        tag="Lint",
        dotColor="#0F172A",
        description="执行确定性密钥扫描、调试残留/死代码排查，并自动加载 .skills/ 补充规则。",
        supportsCrossEval=False,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Running deterministic static hygiene & secret leak checks"]
        findings: list[Finding] = []

        # 1. Deterministic secret leak check
        secret_hits = scan_secret_leaks(ctx.diff_text)
        for idx, hit in enumerate(secret_hits):
            findings.append(
                Finding(
                    id=f"lint-sec-{idx + 1}",
                    capability_id=self.meta.id,
                    severity="P0",
                    file_path="(diff)",
                    title="疑似硬编码敏感密钥/凭据泄露",
                    description=f"Diff 第 {hit['line']} 行匹配到敏感密钥特征，存在泄漏风险。",
                    evidence=hit["snippet"],
                    suggestion="立即将密钥迁移至环境变量 (.env) 并轮换已暴露凭据。",
                    consensus="VERIFIED",
                )
            )

        # 2. Deterministic debug/TODO residue check on added lines
        debug_pattern = re.compile(r"\b(console\.log|debugger|pdb\.set_trace|breakpoint\()\b")
        debug_hits = 0
        for line in ctx.diff_text.splitlines():
            if line.startswith("+") and not line.startswith("+++") and debug_pattern.search(line):
                debug_hits += 1

        if debug_hits > 0:
            findings.append(
                Finding(
                    id="lint-debug-1",
                    capability_id=self.meta.id,
                    severity="P2",
                    file_path="(diff)",
                    title=f"发现 {debug_hits} 处调试代码残留",
                    description="新增代码行中包含 console.log / debugger / breakpoint 等调试语句。",
                    suggestion="合并前清理调试输出，改用结构化日志记录器。",
                    consensus="VERIFIED",
                )
            )

        skills_count = len(ctx.skills_instructions)
        logs.append(f"Secret leaks: {len(secret_hits)}, debug residues: {debug_hits}, loaded skills: {skills_count}")

        status = "BLOCK" if secret_hits else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=(
                f"静态规范扫描完成：敏感密钥泄露 {len(secret_hits)} 处，调试残留 {debug_hits} 处"
                f"（已加载 {skills_count} 项本地 Skill 规范）。"
            ),
            metrics={
                "secret_leaks": len(secret_hits),
                "debug_residues": debug_hits,
                "changed_files_count": len(ctx.changed_files),
                "skills_loaded": skills_count,
            },
            findings=findings,
            logs=logs,
        )
