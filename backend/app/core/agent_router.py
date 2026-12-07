"""
L1 Deterministic Hard Router for EVALS-Studio Agent Workspace.

Performs zero-LLM deterministic extraction of explicit user directives:
- `@<eval_template>` -> locks exact layers, order, evalMode, and bound report template (Fixed-Template Fast Path)
- `/<skill_name>` -> injects active workspace `.skills/` specification rules
- `#<commit_sha>` -> pins target commit snapshot
- `《<report_template>》` or `@<report_template>` -> overrides output report template
- Uploaded `attachmentIds` -> loads parsed PDF / Markdown / code requirements scoped strictly by repo_id
- Deterministic evaluation-intent classification -> tells Completion Verifier whether `run_eval_pipeline` is mandatory
"""

import contextlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from sqlalchemy.orm import Session

from ..models_db import AttachmentDB, EvalTemplateDB, RepoDB, ReportTemplateDB
from ..services.workspace_service import scan_skills

_SHA_PATTERN = re.compile(r"#([0-9a-fA-F]{7,40})\b")
_SKILL_TOKEN_PATTERN = re.compile(r"(?:^|\s)/([a-zA-Z0-9._\-]+)")

_EVAL_INTENT_KEYWORDS = (
    "评测",
    "测试",
    "审阅",
    "审计",
    "扫描",
    "压测",
    "回归",
    "核验",
    "验收",
    "漏洞",
    "安全",
    "鉴权",
    "越权",
    "幻觉",
    "并发",
    "幂等",
    "契约",
    "等价类",
    "边界",
    "供应链",
    "性能",
    "死代码",
    "提测",
    "cve",
    "sca",
    "rag",
    "eval",
    "audit",
    "lint",
    "fuzz",
    "test",
    "benchmark",
    "regression",
)

_READONLY_QA_HINTS = (
    "解释一下",
    "什么意思",
    "改了哪几个文件",
    "改了什么",
    "有哪些分支",
    "介绍一下",
    "怎么用",
    "目录结构",
    "explain",
    "what changed",
    "summarize commit",
)


@dataclass
class MatchedEvalTemplate:
    id: str
    name: str
    layers: list[list[str]]
    eval_mode: Literal["同步评测", "交叉评测"]
    primary_model: str
    candidate_models: list[str]
    inherit_chat_model: bool
    bound_report_template_id: str


@dataclass
class ParsedAgentIntent:
    route_mode: Literal["fixed_template", "autonomous_loop"]
    requires_evaluation: bool
    matched_eval_template: MatchedEvalTemplate | None = None
    report_template_id: str = "rtpl-1"
    report_template_name: str = ""
    matched_skill_names: list[str] = field(default_factory=list)
    skills_instructions: list[str] = field(default_factory=list)
    branch: str = ""
    commit_sha: str = ""
    requirements_text: str = ""
    attachment_names: list[str] = field(default_factory=list)
    routing_notes: list[str] = field(default_factory=list)


def _detect_requires_evaluation(
    user_text: str,
    *,
    has_eval_template: bool,
    has_skills: bool,
) -> bool:
    if has_eval_template or has_skills:
        return True
    lower = (user_text or "").lower()
    has_eval_kw = any(kw in lower for kw in _EVAL_INTENT_KEYWORDS)
    if has_eval_kw:
        return True
    if any(hint in lower for hint in _READONLY_QA_HINTS):
        return False
    return False


def _extract_mentioned_branch(text: str, available_branches: list[str]) -> str:
    """Detect if the user explicitly named one of the repository's branches in their prompt."""
    if not text or not available_branches:
        return ""
    # Prefer longest branch name first to avoid partial matches (e.g. feat/guard vs feat)
    for b in sorted({br.strip() for br in available_branches if br and br.strip()}, key=len, reverse=True):
        esc = re.escape(b)
        patterns = (
            rf"(?:分支|branch)\s*[`'\"]?{esc}[`'\"]?(?:\b|$|\s|上|的|执行|进行|做)",
            rf"[`'\"]?{esc}[`'\"]?\s*(?:分支|branch)",
            rf"(?:在|对|切到|切换|评测|测试|检查|回归|on)\s+[`'\"]?{esc}[`'\"]?(?:\s+上|\s|$|，|。)",
        )
        if any(re.search(pat, text, flags=re.IGNORECASE) for pat in patterns):
            return b
    return ""


def _resolve_commit_sha_for_branch(repo: RepoDB, target_branch: str) -> str:
    """Resolve the exact tip commit SHA for `target_branch` without substituting another branch's SHA."""
    if repo.type == "Local Git" and repo.address and Path(repo.address).exists() and target_branch:
        try:
            from git import Repo as GitRepo

            g_repo = GitRepo(repo.address, search_parent_directories=False)
            try:
                return g_repo.commit(target_branch).hexsha[:7]
            finally:
                g_repo.close()
        except Exception:
            pass

    if repo.commits_json:
        try:
            commits = json.loads(repo.commits_json)
            if target_branch:
                matched = [c for c in commits if c.get("branch") == target_branch]
                if matched:
                    return str(matched[0].get("sha") or "")
                return ""
            if commits:
                return str(commits[0].get("sha") or "")
        except Exception:
            pass
    return ""


def parse_agent_request(
    db: Session,
    *,
    user_text: str,
    repo_id: str | None = None,
    attachment_ids: list[str] | None = None,
    explicit_branch: str = "",
    explicit_commit_sha: str = "",
) -> ParsedAgentIntent:
    """Deterministically parse templates, skills, commits, attachments, and execution route."""
    text = (user_text or "").strip()
    notes: list[str] = []

    # 1. Match `@<eval_template>` against enabled EvalTemplateDB (longest name first)
    enabled_eval_tpls = (
        db.query(EvalTemplateDB)
        .filter(EvalTemplateDB.enabled == True)  # noqa: E712
        .all()
    )
    enabled_eval_tpls.sort(key=lambda t: len(t.name or ""), reverse=True)

    matched_eval: MatchedEvalTemplate | None = None
    for tpl in enabled_eval_tpls:
        if tpl.name and f"@{tpl.name}" in text:
            raw_layers = json.loads(tpl.layers_json or "[]")
            clean_layers = [[c for c in layer if c] for layer in raw_layers if layer]
            if clean_layers:
                matched_eval = MatchedEvalTemplate(
                    id=tpl.id,
                    name=tpl.name,
                    layers=clean_layers,
                    eval_mode="同步评测" if tpl.eval_mode == "同步评测" else "交叉评测",
                    primary_model=tpl.primary_model or "",
                    candidate_models=json.loads(tpl.candidate_models_json or "[]"),
                    inherit_chat_model=bool(tpl.inherit_chat_model),
                    bound_report_template_id=tpl.bound_report_template_id or "rtpl-1",
                )
                notes.append(
                    f"L1 硬路由命中固定模板「@{tpl.name}」：{len(clean_layers)} 阶段 / "
                    f"{sum(len(layer) for layer in clean_layers)} 项能力，按固定顺序执行。"
                )
                break

    # 2. Match explicit report template override (`《模板名》` or `@模板名` or direct mention)
    enabled_report_tpls = (
        db.query(ReportTemplateDB)
        .filter(ReportTemplateDB.enabled == True)  # noqa: E712
        .all()
    )
    enabled_report_tpls.sort(key=lambda r: len(r.name or ""), reverse=True)

    report_tpl_id = matched_eval.bound_report_template_id if matched_eval else "rtpl-1"
    report_tpl_name = ""
    for rt in enabled_report_tpls:
        if rt.name and (f"《{rt.name}》" in text or f"@{rt.name}" in text or rt.name in text):
            report_tpl_id = rt.id
            report_tpl_name = rt.name
            notes.append(f"锁定输出报告模板：「{rt.name}」({rt.id})")
            break
    if not report_tpl_name:
        bound = db.get(ReportTemplateDB, report_tpl_id)
        if bound:
            report_tpl_name = bound.name

    # 3. Match `/<skill>` tokens against workspace `.skills/`
    skill_tokens = [m.group(1).strip().lower() for m in _SKILL_TOKEN_PATTERN.finditer(text)]
    workspace_skills = scan_skills()
    matched_skill_names: list[str] = []
    skills_instructions: list[str] = []
    for sk in workspace_skills:
        sk_id = str(sk.get("id") or "").lower()
        sk_name = str(sk.get("name") or "").lower()
        if any(tok in {sk_id, sk_name} for tok in skill_tokens):
            matched_skill_names.append(str(sk.get("name") or sk_id))
            p = sk.get("path")
            if p and Path(p).exists():
                with contextlib.suppress(OSError):
                    skills_instructions.append(Path(p).read_text(encoding="utf-8", errors="ignore")[:3000])
    if matched_skill_names:
        notes.append(f"装载附加 Skill 规范：{', '.join('/' + n for n in matched_skill_names)}")

    # 4. Resolve target branch and exact commit SHA (never mix branch A with branch B's SHA)
    repo = db.get(RepoDB, repo_id) if repo_id else None
    repo_branches: list[str] = []
    if repo and repo.branches_json:
        with contextlib.suppress(Exception):
            repo_branches = json.loads(repo.branches_json) or []

    mentioned_branch = _extract_mentioned_branch(text, repo_branches)
    resolved_branch = (
        mentioned_branch
        or (explicit_branch or "").strip()
        or (repo_branches[0] if repo_branches else "main")
    )
    if mentioned_branch:
        notes.append(f"锁定目标分支：{mentioned_branch}")

    sha_match = _SHA_PATTERN.search(text)
    commit_sha = explicit_commit_sha.strip() or (sha_match.group(1) if sha_match else "")
    if sha_match:
        notes.append(f"锁定目标提交快照：#{commit_sha}")
    elif not commit_sha and repo is not None:
        commit_sha = _resolve_commit_sha_for_branch(repo, resolved_branch)
        if commit_sha:
            notes.append(f"解析分支 `{resolved_branch}` 最新提交：#{commit_sha}")

    # 5. Load uploaded attachments (strictly scoped by repo_id)
    req_parts: list[str] = []
    att_names: list[str] = []
    if attachment_ids:
        q = db.query(AttachmentDB).filter(AttachmentDB.id.in_(attachment_ids))
        if repo_id:
            q = q.filter(AttachmentDB.repo_id == repo_id)
        for att in q.all():
            att_names.append(att.name)
            if att.extracted_text:
                req_parts.append(f"### 上传文档：{att.name}\n{att.extracted_text[:6000]}")
    if att_names:
        notes.append(f"注入外部需求/文档附件：{', '.join(att_names)}")

    requires_eval = _detect_requires_evaluation(
        text,
        has_eval_template=matched_eval is not None,
        has_skills=bool(matched_skill_names),
    )
    route_mode: Literal["fixed_template", "autonomous_loop"] = (
        "fixed_template" if matched_eval is not None else "autonomous_loop"
    )
    if route_mode == "autonomous_loop":
        notes.append(
            "L1 路由进入自主工具循环："
            + ("强制评测验收门禁已开启（必须真实执行评测工具方可结束）。" if requires_eval else "轻量问答/查仓模式。")
        )

    return ParsedAgentIntent(
        route_mode=route_mode,
        requires_evaluation=requires_eval,
        matched_eval_template=matched_eval,
        report_template_id=report_tpl_id,
        report_template_name=report_tpl_name,
        matched_skill_names=matched_skill_names,
        skills_instructions=skills_instructions,
        branch=resolved_branch,
        commit_sha=commit_sha,
        requirements_text="\n\n".join(req_parts),
        attachment_names=att_names,
        routing_notes=notes,
    )
