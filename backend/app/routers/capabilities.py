"""REST endpoints for listing and executing atomic evaluation capabilities."""

import time
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..capabilities.base import CapabilityMeta, CapabilityResult, EvalContext, Finding, ModelEndpoint
from ..capabilities.registry import execute_capability, get_capability, list_capabilities_meta
from ..config import settings
from ..core.reporter import persist_report_file, render_report_markdown
from ..database import get_db
from ..models_db import AppSettingDB, AttachmentDB, ModelConfigDB, RepoDB, ReportTemplateDB
from ..services.git_service import get_commit_diff
from ..services.workspace_service import scan_skills

router = APIRouter(prefix="/api/capabilities", tags=["capabilities"])


class CapabilityRunIn(BaseModel):
    repoId: str | None = None
    branch: str = "main"
    commitSha: str = ""
    diffText: str | None = None
    changedFiles: list[str] = Field(default_factory=list)
    requirementsText: str = ""
    attachmentIds: list[str] = Field(default_factory=list)
    evalMode: Literal["同步评测", "交叉评测"] = "交叉评测"
    primaryModel: str | None = None
    candidateModels: list[str] = Field(default_factory=list)
    priorFindings: list[Finding] = Field(default_factory=list)
    extraParams: dict[str, Any] = Field(default_factory=dict)
    persistReport: bool = False
    reportTemplateId: str = "rtpl-1"


class CapabilityRunOut(BaseModel):
    result: CapabilityResult
    reportMarkdown: str | None = None
    reportPath: str | None = None


def _resolve_model_endpoint(db: Session, model_name: str | None) -> ModelEndpoint:
    if model_name:
        row = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.name == model_name, ModelConfigDB.enabled == True)  # noqa: E712
            .order_by(ModelConfigDB.created_at.asc())
            .first()
        )
        if row:
            return ModelEndpoint(
                name=row.name,
                provider=row.provider,
                base_url=row.base_url,
                api_key=row.api_key,
            )
    first_enabled = (
        db.query(ModelConfigDB)
        .filter(ModelConfigDB.enabled == True)  # noqa: E712
        .order_by(ModelConfigDB.created_at.asc())
        .first()
    )
    if first_enabled:
        return ModelEndpoint(
            name=first_enabled.name,
            provider=first_enabled.provider,
            base_url=first_enabled.base_url,
            api_key=first_enabled.api_key,
        )
    return ModelEndpoint(
        name=model_name or "deepseek-flash",
        provider="deepseek",
        base_url=settings.deepseek_base_url,
        api_key=settings.deepseek_api_key,
    )


def _load_skills_text(repo_address: str | None) -> list[str]:
    extra_dirs: list[Path] = []
    if repo_address and Path(repo_address).exists():
        extra_dirs.append(Path(repo_address) / ".skills")
    skills = scan_skills(extra_dirs=extra_dirs)
    instructions: list[str] = []
    for sk in skills:
        sk_path = sk.get("path")
        if sk_path and Path(sk_path).exists():
            try:
                instructions.append(Path(sk_path).read_text(encoding="utf-8", errors="ignore")[:3000])
            except Exception:
                continue
    return instructions


def _format_findings_markdown(findings: list[Finding]) -> str:
    if not findings:
        return "未发现高危缺陷，全部校验项通过。"
    lines = [
        "| 文件路径 | 风险等级 | 核验状态 | 问题描述 | 修复建议 |",
        "| :--- | :---: | :---: | :--- | :--- |",
    ]
    for f in findings:
        fp = f.file_path or "-"
        desc = f"{f.title}：{f.description}".replace("\n", " ").replace("|", "\\|")
        sugg = (f.suggestion or "-").replace("\n", " ").replace("|", "\\|")
        lines.append(f"| `{fp}` | **{f.severity}** | {f.consensus} | {desc} | {sugg} |")
    return "\n".join(lines)


@router.get("", response_model=list[CapabilityMeta])
def list_capabilities():
    return list_capabilities_meta()


@router.post("/{cap_id}/run", response_model=CapabilityRunOut)
async def run_single_capability(
    cap_id: str,
    body: CapabilityRunIn,
    db: Session = Depends(get_db),
):
    if get_capability(cap_id) is None:
        raise HTTPException(status_code=404, detail=f"原子能力不存在: {cap_id}")

    repo_row = db.get(RepoDB, body.repoId) if body.repoId else None
    repo_name = repo_row.name if repo_row else "standalone"
    repo_type = repo_row.type if repo_row else "Local Git"
    repo_address = repo_row.address if repo_row else ""
    commit_sha = body.commitSha
    commit_msg = ""
    changed_files = list(body.changedFiles)
    diff_text = body.diffText or ""

    # Pull real Git commit diff automatically when repo + commitSha are supplied without explicit diffText
    if repo_row and commit_sha and not diff_text:
        try:
            diff_data = await get_commit_diff(repo_row.id, repo_row.type, repo_row.address, commit_sha)
            diff_text = diff_data.get("diffText", "")
            commit_msg = diff_data.get("message", "")
            if not changed_files:
                changed_files = diff_data.get("changedFiles", [])
        except Exception:
            pass

    # Merge uploaded attachment texts scoped strictly to the active repository
    req_parts = [body.requirementsText.strip()] if body.requirementsText.strip() else []
    if body.attachmentIds:
        att_query = db.query(AttachmentDB).filter(AttachmentDB.id.in_(body.attachmentIds))
        if repo_row is not None:
            att_query = att_query.filter(AttachmentDB.repo_id == repo_row.id)
        for att in att_query.all():
            if att.extracted_text:
                req_parts.append(f"### 附件：{att.name}\n{att.extracted_text}")

    primary_ep = _resolve_model_endpoint(db, body.primaryModel)
    candidate_eps = [_resolve_model_endpoint(db, name) for name in body.candidateModels]
    if body.evalMode == "交叉评测" and not candidate_eps:
        other = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.enabled == True, ModelConfigDB.name != primary_ep.name)  # noqa: E712
            .first()
        )
        if other:
            candidate_eps.append(
                ModelEndpoint(
                    name=other.name,
                    provider=other.provider,
                    base_url=other.base_url,
                    api_key=other.api_key,
                )
            )

    run_id = f"caprun-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
    ctx = EvalContext(
        run_id=run_id,
        repo_id=repo_row.id if repo_row else "standalone",
        repo_name=repo_name,
        repo_type=repo_type,
        repo_address=repo_address,
        branch=body.branch,
        commit_sha=commit_sha,
        commit_message=commit_msg,
        changed_files=changed_files,
        diff_text=diff_text,
        requirements_text="\n\n".join(req_parts),
        skills_instructions=_load_skills_text(repo_address),
        eval_mode=body.evalMode,
        primary_model=primary_ep,
        candidate_models=candidate_eps,
        prior_findings=body.priorFindings,
        extra_params=body.extraParams,
    )

    result = await execute_capability(cap_id, ctx)

    report_md: str | None = None
    report_path: str | None = None
    if body.persistReport:
        tpl_row = db.get(ReportTemplateDB, body.reportTemplateId)
        tpl_md = (
            tpl_row.markdown
            if tpl_row
            else "# 原子能力评测报告\n\n> 仓库：{{ repo_name }} · 提交：{{ commit_sha }}\n\n{{ cross_review_findings }}\n\n{{ sandbox_results }}\n\n判定：**{{ block_status }}**"
        )
        if result.status in ("BLOCK", "ERROR"):
            verdict = "BLOCK 拦截"
        elif result.status == "SKIPPED":
            verdict = "SKIPPED 未执行"
        elif result.status == "WARN":
            verdict = "WARN 关注"
        else:
            verdict = "PASS 通过"
        models_label = " × ".join([primary_ep.name] + [c.name for c in candidate_eps])
        report_md = render_report_markdown(
            tpl_md,
            {
                "repo_name": repo_name,
                "branch": body.branch,
                "commit_sha": commit_sha or "HEAD",
                "models": models_label,
                "cross_review_findings": _format_findings_markdown(result.findings),
                "sandbox_results": f"**{result.capability_name}**：{result.summary}\n\n指标：`{result.metrics}`",
                "block_status": verdict,
            },
        )
        if "block_status" not in tpl_md:
            report_md = report_md.rstrip() + f"\n\n---\n\n> **门禁判定**：**{verdict}**\n"
        setting_row = db.get(AppSettingDB, "default_report_dir")
        save_dir = (
            (repo_row.custom_report_dir if repo_row and repo_row.custom_report_dir else None)
            or (setting_row.value if setting_row else str(settings.default_report_dir))
        )
        saved_file = persist_report_file(
            markdown_content=report_md,
            save_dir=save_dir,
            repo_name=repo_name,
            commit_sha=commit_sha or "HEAD",
            run_id=run_id,
        )
        report_path = str(saved_file)

    return CapabilityRunOut(
        result=result,
        reportMarkdown=report_md,
        reportPath=report_path,
    )
