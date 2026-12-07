"""Category 1 capabilities: dual-model review, fact-checking, AST code hygiene, and security audit."""

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from ..core.guardrails import safe_truncate, scan_secret_leaks
from ..engines.sca_engine import discover_project_dependencies, query_osv_vulnerabilities
from ..engines.static_engine import run_ast_lint_scan, run_security_static_audit
from ..services.llm_service import chat_completion, extract_json_block
from ..services.sandbox_service import commit_scoped_scan_root
from .base import BaseCapability, CapabilityMeta, CapabilityResult, EvalContext, Finding, ModelEndpoint


def build_context_block(ctx: EvalContext) -> str:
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
    diff_body = ctx.diff_text.strip() or "(Empty diff — review repository context & requirements)"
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
    summary_match = re.search(r'"summary"\s*:\s*"([^"]+)"', res["content"])
    fallback_summary = summary_match.group(1) if summary_match else res["content"][:200]
    return [], fallback_summary, None


def _issues_semantically_match(title_a: str, desc_a: str, title_b: str, desc_b: str) -> bool:
    """Determine whether two reviewer findings refer to the same underlying defect (not merely the same file)."""
    from difflib import SequenceMatcher

    ta = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (title_a or "").lower()).strip()
    tb = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (title_b or "").lower()).strip()
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    if SequenceMatcher(None, ta, tb).ratio() >= 0.55:
        return True
    # Compare meaningful tokens (2+ chars, or CJK bigrams) across title + description
    def _tokens(s: str) -> set[str]:
        toks = set(re.findall(r"[a-z0-9_]{3,}", s.lower()))
        cjk = "".join(re.findall(r"[\u4e00-\u9fff]+", s))
        for i in range(max(0, len(cjk) - 1)):
            toks.add(cjk[i : i + 2])
        return toks

    tok_a = _tokens(f"{title_a} {desc_a}")
    tok_b = _tokens(f"{title_b} {desc_b}")
    if not tok_a or not tok_b:
        return False
    overlap = len(tok_a & tok_b) / min(len(tok_a), len(tok_b))
    return overlap >= 0.45


class DualModelReviewCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-dual",
        name="双模型交叉审阅",
        category="代码审阅与静态安全",
        iconKind="dual",
        tag="交叉审阅",
        dotColor="#0F172A",
        description="双模型并行独立盲审代码变更，自动提炼共识缺陷并标记模型分歧。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        context_block = build_context_block(ctx)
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

        partial_error = bool(err_a or err_b)
        if err_a:
            logs.append(f"Reviewer A ({reviewer_a.name}) failed: {err_a}")
        if err_b:
            logs.append(f"Reviewer B ({reviewer_b.name}) failed: {err_b}")

        findings: list[Finding] = []
        matched_b: set[int] = set()

        for idx, it in enumerate(items_a):
            title_a = str(it.get("title") or f"审阅发现 #{idx + 1}")
            desc_a = str(it.get("description") or "")
            file_a = str(it.get("file_path") or "")
            consensus = "SINGLE" if partial_error else "DISPUTED"
            if not partial_error:
                for b_idx, it_b in enumerate(items_b):
                    if b_idx in matched_b:
                        continue
                    file_b = str(it_b.get("file_path") or "")
                    title_b = str(it_b.get("title") or "")
                    desc_b = str(it_b.get("description") or "")
                    same_scope = (not file_a or not file_b) or (file_a == file_b)
                    if same_scope and _issues_semantically_match(title_a, desc_a, title_b, desc_b):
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
                    description=desc_a,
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
                    consensus="SINGLE" if partial_error else "DISPUTED",
                )
            )

        if partial_error:
            failed_side = reviewer_a.name if err_a else reviewer_b.name
            failed_msg = err_a or err_b or "调用失败"
            findings.append(
                Finding(
                    id="dual-partial-err",
                    capability_id=self.meta.id,
                    severity="P1",
                    file_path="(dual-review)",
                    title=f"双模型交叉审阅降级：{failed_side} 调用失败",
                    description=f"仅完成单侧审阅（错误：{failed_msg}），无法达成双模型交叉共识。",
                    suggestion="检查失败侧模型凭证与连通性后重新执行交叉审阅。",
                    consensus="VERIFIED",
                )
            )

        review_findings = [f for f in findings if f.id != "dual-partial-err"]
        consensus_cnt = sum(1 for f in review_findings if f.consensus == "CONSENSUS")
        total_cnt = len(review_findings)
        consensus_rate = 0.0 if partial_error else (round((consensus_cnt / total_cnt) * 100, 1) if total_cnt > 0 else 100.0)
        has_blocker = any(f.severity == "P0" and f.consensus == "CONSENSUS" for f in review_findings)
        status = "BLOCK" if has_blocker else ("WARN" if (findings or partial_error) else "PASS")

        logs.append(f"Reviewer A ({reviewer_a.name}): {len(items_a)}; Reviewer B ({reviewer_b.name}): {len(items_b)}")
        logs.append(f"Consensus rate: {consensus_rate}% ({consensus_cnt}/{total_cnt}, partial_error={partial_error})")

        if partial_error:
            summary = f"双模型交叉审阅降级为单侧审阅（一侧失败，无法计入双审共识），当前发现 {total_cnt} 项。"
        else:
            summary = (
                f"双模型（{reviewer_a.name} × {reviewer_b.name}）检出 {total_cnt} 项问题"
                f"（共识 {consensus_cnt}，分歧 {total_cnt - consensus_cnt}，一致性 {consensus_rate}%）。"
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
        category="代码审阅与静态安全",
        iconKind="check",
        tag="事实核验",
        dotColor="#86CCCA",
        description="对照原始 Git Diff 与需求文档复核审阅结论，剔除误报与幻觉。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Fact-Check verification started"]
        if not ctx.prior_findings:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="PASS",
                summary="上游审阅无待核验高危缺陷，事实核验通过。",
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
            f"{build_context_block(ctx)}"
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
            max_tokens=2048,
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
        logs.append(f"Verified {len(verified_findings)}, dismissed {dismissed_cnt} false positives.")

        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status="BLOCK" if has_p0 else ("WARN" if verified_findings else "PASS"),
            summary=str(
                parsed.get("summary")
                or f"事实核验完成：确认有效缺陷 {len(verified_findings)} 项，剔除误报 {dismissed_cnt} 项。"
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
        name="代码规范与死代码",
        category="代码审阅与静态安全",
        iconKind="code",
        tag="静态分析",
        dotColor="#0F172A",
        description="调用底层 AST 静态分析引擎检测代码规范与死代码，并扫描密钥泄露与调试残留。",
        supportsCrossEval=False,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Running industrial AST lint scan + secret leak & debug residue check"]
        findings: list[Finding] = []

        # 1. Secret leak scan on diff
        secret_hits = scan_secret_leaks(ctx.diff_text)
        for idx, hit in enumerate(secret_hits):
            findings.append(
                Finding(
                    id=f"lint-sec-{idx + 1}",
                    capability_id=self.meta.id,
                    severity="P0",
                    file_path="(diff)",
                    title="疑似硬编码敏感密钥/凭据泄露",
                    description=f"Diff 第 {hit['line']} 行匹配到敏感凭据特征。",
                    evidence=hit["snippet"],
                    suggestion="迁移至环境变量 (.env) 并立即轮换密钥。",
                    consensus="VERIFIED",
                )
            )

        # 2. Debug residue scan on added lines
        debug_pattern = re.compile(r"\b(console\.log|debugger|pdb\.set_trace|breakpoint\()\b")
        debug_hits = sum(
            1
            for line in ctx.diff_text.splitlines()
            if line.startswith("+") and not line.startswith("+++") and debug_pattern.search(line)
        )
        if debug_hits > 0:
            findings.append(
                Finding(
                    id="lint-debug-1",
                    capability_id=self.meta.id,
                    severity="P2",
                    file_path="(diff)",
                    title=f"发现 {debug_hits} 处调试代码残留",
                    description="新增代码中存在 console.log / debugger / breakpoint 语句。",
                    suggestion="合并前移除调试代码。",
                    consensus="VERIFIED",
                )
            )

        # 3. Industrial AST lint scan on commit-scoped local repository snapshot if available
        ast_issue_count = 0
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
                                id="lint-checkout-err",
                                capability_id=self.meta.id,
                                severity="P0",
                                file_path=ctx.repo_address,
                                title=f"指定提交 `{ctx.commit_sha}` 检出失败",
                                description=err_msg or "只读工作树检出失败。",
                                suggestion="请确认 Commit SHA 有效后重新运行静态规范扫描。",
                                consensus="VERIFIED",
                            )
                        ],
                        logs=logs + [err_msg or "Worktree checkout failed"],
                    )
                # Prefer scanning backend/app or src if present to stay focused
                py_target = scan_root / "backend" / "app" if (scan_root / "backend" / "app").exists() else scan_root
                lint_res = await run_ast_lint_scan(py_target)
                if lint_res["ok"]:
                    ast_issue_count = int(lint_res.get("total", 0))
                    logs.append(f"AST static engine scanned {py_target.name}: {ast_issue_count} issues")
                    for idx, issue in enumerate(lint_res["issues"][:10]):
                        findings.append(
                            Finding(
                                id=f"lint-ast-{idx + 1}",
                                capability_id=self.meta.id,
                                severity="P2",
                                file_path=f"{Path(issue['file']).name}:{issue['line']}",
                                title=f"[{issue['code']}] {issue['message']}",
                                description=issue["message"],
                                suggestion="按规范修复静态分析提示或移除未使用符号。",
                                consensus="VERIFIED",
                            )
                        )

        skills_count = len(ctx.skills_instructions)
        logs.append(f"Secret leaks: {len(secret_hits)}, debug residues: {debug_hits}, AST issues: {ast_issue_count}")
        status = "BLOCK" if secret_hits else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=(
                f"静态分析完成：AST 规范告警 {ast_issue_count} 处，密钥泄露 {len(secret_hits)} 处，"
                f"调试残留 {debug_hits} 处（已载入 {skills_count} 项 Skill）。"
            ),
            metrics={
                "ast_lint_issues": ast_issue_count,
                "secret_leaks": len(secret_hits),
                "debug_residues": debug_hits,
                "changed_files_count": len(ctx.changed_files),
                "skills_loaded": skills_count,
            },
            findings=findings,
            logs=logs,
        )


class SecurityAuditCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-sec",
        name="安全漏洞与鉴权审计",
        category="代码审阅与静态安全",
        iconKind="shield",
        tag="安全审计",
        dotColor="#DC2626",
        description="结合工业级静态安全扫描引擎与越权逻辑审查，排查注入、弱加密与未鉴权裸奔接口。",
        supportsCrossEval=True,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Running industrial static security audit + auth boundary check"]
        findings: list[Finding] = []
        static_count = 0
        static_ran = False
        semantic_ran = False

        # 1. Industrial static security scanner on commit-scoped local repo snapshot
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
                                id="sec-checkout-err",
                                capability_id=self.meta.id,
                                severity="P0",
                                file_path=ctx.repo_address,
                                title=f"指定提交 `{ctx.commit_sha}` 检出失败",
                                description=err_msg or "只读工作树检出失败。",
                                suggestion="请确认 Commit SHA 有效后重新运行安全审计。",
                                consensus="VERIFIED",
                            )
                        ],
                        logs=logs + [err_msg or "Worktree checkout failed"],
                    )
                py_target = scan_root / "backend" / "app" if (scan_root / "backend" / "app").exists() else scan_root
                sec_res = await run_security_static_audit(py_target)
                if sec_res["ok"]:
                    static_ran = True
                    static_count = int(sec_res.get("total", 0))
                    logs.append(f"Static security engine found {static_count} alerts on {py_target.name}")
                    for idx, it in enumerate(sec_res["issues"][:12]):
                        findings.append(
                            Finding(
                                id=f"sec-static-{idx + 1}",
                                capability_id=self.meta.id,
                                severity=it["severity"],  # type: ignore[arg-type]
                                file_path=f"{Path(it['file']).name}:{it['line']}",
                                title=f"[{it['test_id']}] {it['message']}",
                                description=it["message"],
                                evidence=it["code_snippet"],
                                suggestion="遵循 OWASP 安全编码规范修复该高危调用。",
                                consensus="VERIFIED",
                            )
                        )

        # 2. Semantic auth/injection review on diff when diff text is present
        if ctx.diff_text.strip():
            items, _summ, err = await _single_reviewer_pass(
                ctx.primary_model,
                "OWASP Top 10 security vulnerabilities, SQL/command injection, SSRF, IDOR, and unauthenticated exposed API endpoints",
                build_context_block(ctx),
            )
            if err:
                logs.append(f"Semantic security review skipped: {err}")
            else:
                semantic_ran = True
                for idx, it in enumerate(items):
                    sev = str(it.get("severity") or "P1").upper()
                    if sev not in ("P0", "P1", "P2", "INFO"):
                        sev = "P1"
                    findings.append(
                        Finding(
                            id=f"sec-llm-{idx + 1}",
                            capability_id=self.meta.id,
                            severity=sev,  # type: ignore[arg-type]
                            file_path=str(it.get("file_path") or ""),
                            title=str(it.get("title") or f"安全风险 #{idx + 1}"),
                            description=str(it.get("description") or ""),
                            evidence=str(it.get("evidence") or ""),
                            suggestion=str(it.get("suggestion") or ""),
                            consensus="SINGLE",
                        )
                    )

        if not static_ran and not semantic_ran:
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="SKIPPED",
                summary="未提供可扫描的本地代码仓库路径或有效 Diff，未执行静态与语义安全审计。",
                metrics={"executed": False, "static_security_alerts": 0, "total_security_findings": 0},
                findings=[],
                logs=logs + ["Skipped: neither static repository scan nor semantic diff review executed"],
            )

        has_p0 = any(f.severity == "P0" for f in findings)
        status = "BLOCK" if has_p0 else ("WARN" if findings else "PASS")
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=f"安全审计完成：静态安全扫描告警 {static_count} 处，累计检出安全与鉴权风险 {len(findings)} 项。",
            metrics={
                "executed": True,
                "static_security_alerts": static_count,
                "total_security_findings": len(findings),
            },
            findings=findings,
            logs=logs,
        )


class DependencyScaCapability(BaseCapability):
    meta = CapabilityMeta(
        id="cap-sca",
        name="依赖包 CVE 供应链扫描",
        category="代码审阅与静态安全",
        iconKind="shield",
        tag="供应链安全",
        dotColor="#DC2626",
        description="解析多语言依赖清单与锁文件，联动开源漏洞库排查已知 CVE/GHSA 与供应链风险。",
        supportsCrossEval=False,
        usesSandbox=False,
    )

    async def execute(self, ctx: EvalContext) -> CapabilityResult:
        logs = ["Scanning repository dependency manifests and lockfiles (Python / npm / Go)"]
        findings: list[Finding] = []

        if ctx.repo_type != "Local Git" or not ctx.repo_address or not Path(ctx.repo_address).exists():
            return CapabilityResult(
                capability_id=self.meta.id,
                capability_name=self.meta.name,
                status="WARN",
                summary="未绑定本地仓库目录，已跳过依赖清单与 CVE 供应链扫描。",
                metrics={"manifests_count": 0, "dependencies_count": 0, "cve_count": 0},
                logs=logs + ["Skipped: local repository path unavailable"],
            )

        async with commit_scoped_scan_root(ctx.repo_address, ctx.commit_sha) as (scan_root, ok, err_msg):
            if not ok or scan_root is None:
                return CapabilityResult(
                    capability_id=self.meta.id,
                    capability_name=self.meta.name,
                    status="ERROR",
                    summary=err_msg or "指定提交工作树检出失败，拒绝回退扫描当前工作目录。",
                    metrics={"manifests_count": 0, "dependencies_count": 0, "cve_count": 0, "worktree_isolated": False},
                    findings=[
                        Finding(
                            id="sca-checkout-err",
                            capability_id=self.meta.id,
                            severity="P0",
                            file_path=ctx.repo_address,
                            title=f"指定提交 `{ctx.commit_sha}` 只读工作树检出失败",
                            description=err_msg or "无法检出指定提交对应的依赖清单快照。",
                            suggestion="请确认目标分支与 Commit SHA 有效后重新发起供应链扫描。",
                            consensus="VERIFIED",
                        )
                    ],
                    logs=logs + [err_msg or "Worktree checkout failed"],
                )
            scan = discover_project_dependencies(scan_root)
            if (ctx.commit_sha or "").strip():
                logs.append(f"Scanned isolated commit snapshot `{ctx.commit_sha}`")
        manifests = scan["manifests"]
        deps = scan["dependencies"]
        hygiene = scan["hygiene"]
        logs.append(f"Discovered {len(manifests)} manifest(s), {len(deps)} unique dependency records")

        for idx, h in enumerate(hygiene[:15]):
            findings.append(
                Finding(
                    id=f"sca-hygiene-{idx + 1}",
                    capability_id=self.meta.id,
                    severity=h["severity"],  # type: ignore[arg-type]
                    file_path=h["location"],
                    title=h["title"],
                    description=h["detail"],
                    suggestion="固定依赖版本并提交锁文件，使用 HTTPS 官方镜像源。",
                    consensus="VERIFIED",
                )
            )

        skip_online = bool((ctx.extra_params.get("sca") or {}).get("offline"))
        cve_count = 0
        online_mode = False
        osv_failed = False
        if not skip_online and deps:
            osv = await query_osv_vulnerabilities(deps)
            online_mode = bool(osv["online"])
            if osv["error"] or not online_mode:
                osv_failed = True
                err_detail = str(osv.get("error") or "OSV 在线漏洞库不可用")
                logs.append(err_detail)
                findings.append(
                    Finding(
                        id="sca-osv-unavailable",
                        capability_id=self.meta.id,
                        severity="P1",
                        file_path="(osv.dev)",
                        title="在线 CVE 漏洞库查询失败，供应链检测结果不完整",
                        description=f"已识别 {len(deps)} 项依赖，但在线 OSV 漏洞库请求失败（{err_detail}），不能将未完成检索计为零 CVE 通过。",
                        suggestion="请检查网络连通性或漏洞库服务可用性后重试，若需离线检查请显式配置 extraParams.sca.offline=true。",
                        consensus="VERIFIED",
                    )
                )
            else:
                logs.append(f"Queried OSV vulnerability DB for {osv['queried']} pinned packages")
            for idx, v in enumerate(osv["vulnerabilities"][:20]):
                cve_count += 1
                findings.append(
                    Finding(
                        id=f"sca-cve-{idx + 1}",
                        capability_id=self.meta.id,
                        severity=v["severity"],  # type: ignore[arg-type]
                        file_path=f"{v['source']} ({v['package']}@{v['version']})",
                        title=f"[{v['cve']}] {v['package']}@{v['version']}",
                        description=v["summary"],
                        evidence=f"Ecosystem: {v['ecosystem']}, Advisory: {v['id']}",
                        suggestion=f"请将 {v['package']} 升级至官方修复版本并重新锁定依赖。",
                        consensus="VERIFIED",
                    )
                )

        has_blocker = any(f.severity == "P0" for f in findings)
        has_high_cve = cve_count > 0 and any(f.id.startswith("sca-cve-") and f.severity in {"P0", "P1"} for f in findings)
        status = "BLOCK" if (has_blocker or has_high_cve) else ("WARN" if (findings or osv_failed) else "PASS")
        mode_label = (
            "在线 CVE 检索"
            if online_mode
            else ("在线漏洞库故障降级" if osv_failed else "静态离线供应链检查")
        )
        return CapabilityResult(
            capability_id=self.meta.id,
            capability_name=self.meta.name,
            status=status,  # type: ignore[arg-type]
            summary=(
                f"供应链安全扫描完成（{mode_label}）：解析 {len(manifests)} 份清单 / {len(deps)} 项依赖，"
                f"检出已知 CVE {cve_count} 项，供应链卫生告警 {len(hygiene)} 项。"
            ),
            metrics={
                "manifests_count": len(manifests),
                "dependencies_count": len(deps),
                "cve_count": cve_count,
                "hygiene_alerts": len(hygiene),
                "online_osv": online_mode,
            },
            findings=findings,
            logs=logs,
        )
