import json
import time
from typing import Any

from sqlalchemy.orm import Session

from .models_db import (
    ConversationDB,
    EvalTemplateDB,
    ModelConfigDB,
    RepoDB,
    ReportTemplateDB,
    TaskRecordDB,
)
from .schemas import (
    ArchivedChatSummary,
    ArchivedProjectGroupOut,
    ConversationOut,
    EvalTemplateSchema,
    ModelConfigOut,
    RepoOut,
    ReportTemplateSchema,
    TaskRecordOut,
)
from .services.llm_service import mask_api_key


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def repo_to_out(row: RepoDB) -> RepoOut:
    return RepoOut(
        id=row.id,
        name=row.name,
        type=row.type,  # type: ignore[arg-type]
        address=row.address,
        customReportDir=row.custom_report_dir,
        pinned=bool(row.pinned),
        branches=_loads(row.branches_json, ["main"]),
        commits=_loads(row.commits_json, []),
    )


def conv_to_out(row: ConversationDB) -> ConversationOut:
    return ConversationOut(
        id=row.id,
        repoId=row.repo_id,
        title=row.title,
        pinned=bool(row.pinned),
        updatedAt=row.updated_at_label,
        messages=_loads(row.messages_json, []),
    )


def eval_tpl_to_out(row: EvalTemplateDB) -> EvalTemplateSchema:
    return EvalTemplateSchema(
        id=row.id,
        name=row.name,
        tags=_loads(row.tags_json, []),
        desc=row.desc,
        enabled=bool(row.enabled),
        hierarchyMode=row.hierarchy_mode,  # type: ignore[arg-type]
        inheritChatModel=bool(row.inherit_chat_model),
        primaryModel=row.primary_model,
        candidateModels=_loads(row.candidate_models_json, []),
        evalMode=row.eval_mode,  # type: ignore[arg-type]
        layers=_loads(row.layers_json, [[], [], []]),
        boundReportTemplateId=row.bound_report_template_id,
    )


def report_tpl_to_out(row: ReportTemplateDB) -> ReportTemplateSchema:
    return ReportTemplateSchema(
        id=row.id,
        name=row.name,
        tags=_loads(row.tags_json, []),
        enabled=bool(row.enabled),
        markdown=row.markdown,
    )


def model_to_out(row: ModelConfigDB) -> ModelConfigOut:
    has_key = bool(row.api_key and row.api_key.strip())
    return ModelConfigOut(
        id=row.id,
        name=row.name,
        provider=row.provider,
        providerLabel=row.provider_label,
        enabled=bool(row.enabled),
        baseUrl=row.base_url,
        hasApiKey=has_key,
        apiKeyMasked=mask_api_key(row.api_key),
    )


def _relative_time_label(created_at_ms: int, fallback: str) -> str:
    if not created_at_ms:
        return fallback or "刚刚"
    diff_sec = max(0, int((time.time() * 1000 - created_at_ms) / 1000))
    if diff_sec < 60:
        return "刚刚"
    if diff_sec < 3600:
        return f"{diff_sec // 60} 分钟前"
    if diff_sec < 86400:
        return f"{diff_sec // 3600} 小时前"
    return f"{diff_sec // 86400} 天前"


def task_to_out(row: TaskRecordDB) -> TaskRecordOut:
    layers = _loads(row.layers_json, [])
    checkpoint = _loads(row.checkpoint_json, {})
    completed_idx = int(checkpoint.get("completed_layer_idx", -1))
    has_pending_layers = isinstance(layers, list) and len(layers) > 0 and completed_idx < len(layers) - 1
    has_pending_report = bool(checkpoint.get("report_pending"))
    can_resume = row.status == "异常" and (has_pending_layers or has_pending_report)
    return TaskRecordOut(
        id=row.id,
        name=row.name,
        repoId=row.repo_id,
        repoName=row.repo_name,
        branch=row.branch,
        commitSha=row.commit_sha,
        driver=row.driver,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        progressPct=int(row.progress_pct),
        createdAt=int(row.created_at),
        timeLabel=_relative_time_label(int(row.created_at), row.time_label),
        modelsLabel=row.models_label,
        savePath=row.save_path,
        cardStates=_loads(row.card_states_json, []),
        stages=_loads(row.stages_json, []),
        reportMarkdown=row.report_markdown,
        logs=_loads(row.logs_json, []),
        layers=layers,
        reportPath=row.report_path,
        canResume=can_resume,
        failFast=bool(checkpoint.get("fail_fast", True)),
        gate=checkpoint.get("gate"),
        skippedCapabilities=list(checkpoint.get("skipped_capabilities") or []),
    )


def build_archived_groups(db: Session) -> list[ArchivedProjectGroupOut]:
    repos_by_id = {r.id: r for r in db.query(RepoDB).all()}
    archived_convs = db.query(ConversationDB).filter(ConversationDB.archived == True).all()  # noqa: E712
    archived_repos = db.query(RepoDB).filter(RepoDB.archived == True).all()  # noqa: E712

    groups: dict[str, ArchivedProjectGroupOut] = {}
    for repo in archived_repos:
        groups[repo.id] = ArchivedProjectGroupOut(
            repoId=repo.id,
            repoName=repo.name,
            wholeRepoArchived=True,
            expanded=True,
            conversations=[],
        )

    for conv in archived_convs:
        repo = repos_by_id.get(conv.repo_id)
        if conv.repo_id not in groups:
            groups[conv.repo_id] = ArchivedProjectGroupOut(
                repoId=conv.repo_id,
                repoName=repo.name if repo else conv.repo_id,
                wholeRepoArchived=bool(repo.archived) if repo else False,
                expanded=True,
                conversations=[],
            )
        groups[conv.repo_id].conversations.append(
            ArchivedChatSummary(
                id=conv.id,
                title=conv.title,
                archivedDate=conv.archived_date or "12-04",
            )
        )

    return list(groups.values())
