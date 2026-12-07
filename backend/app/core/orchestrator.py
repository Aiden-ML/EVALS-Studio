"""
Native microkernel async hierarchical orchestrator for EVALS-Studio.

Executes dynamic multi-layer evaluation pipelines:
- Outer layers run strictly serially with cross-layer Finding handoff (`prior_findings`).
- Capabilities within each layer execute concurrently via `asyncio.gather` under kernel guardrails.
- Every capability completion & layer boundary persists to SQLite (`tasks` + `checkpoint_json`)
  and broadcasts fine-grained live SSE events to subscribed UI clients.
- Supports Fail-Fast circuit breaking, graceful task cancellation, and checkpoint-based resume.
"""

import asyncio
import contextlib
import json
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..capabilities.base import CapabilityResult, EvalContext, Finding, ModelEndpoint
from ..capabilities.registry import execute_capability, get_capability
from ..config import settings
from ..database import SessionLocal
from ..models_db import AppSettingDB, AttachmentDB, ModelConfigDB, RepoDB, ReportTemplateDB, TaskRecordDB
from ..serializers import task_to_out
from ..services.git_service import get_commit_diff
from ..services.workspace_service import scan_skills
from .reporter import persist_report_file, render_report_markdown


class TaskEventBus:
    """In-process pub/sub event bus delivering real-time SSE events per task_id."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._active_runs: dict[str, asyncio.Task[Any]] = {}
        self._cancelled: set[str] = set()

    def subscribe(self, task_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._subscribers.setdefault(task_id, set()).add(q)
        return q

    def unsubscribe(self, task_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(task_id)
        if subs:
            subs.discard(q)
            if not subs:
                self._subscribers.pop(task_id, None)

    def publish(self, task_id: str, event_type: str, data: dict[str, Any]) -> None:
        subs = self._subscribers.get(task_id)
        if not subs:
            return
        packet = {"event": event_type, "data": data}
        for q in list(subs):
            try:
                q.put_nowait(packet)
            except asyncio.QueueFull:
                # Drop oldest item on slow consumers to avoid stalling execution
                try:
                    q.get_nowait()
                    q.put_nowait(packet)
                except Exception:
                    pass

    def register_run(self, task_id: str, bg_task: asyncio.Task[Any]) -> None:
        self._cancelled.discard(task_id)
        self._active_runs[task_id] = bg_task

        def _cleanup(_t: asyncio.Task[Any]) -> None:
            if self._active_runs.get(task_id) is _t:
                self._active_runs.pop(task_id, None)
            self._cancelled.discard(task_id)

        bg_task.add_done_callback(_cleanup)

    def is_running(self, task_id: str) -> bool:
        t = self._active_runs.get(task_id)
        return t is not None and not t.done()

    def is_cancelled(self, task_id: str) -> bool:
        return task_id in self._cancelled

    def request_cancel(self, task_id: str) -> bool:
        self._cancelled.add(task_id)
        t = self._active_runs.get(task_id)
        if t is not None and not t.done():
            t.cancel()
            return True
        return False


task_bus = TaskEventBus()


def _now_ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _format_duration(ms: int) -> str:
    if ms < 1000:
        return f"{ms}ms"
    return f"{ms / 1000:.1f}s"


def _resolve_model(db: Session, model_name: str | None) -> ModelEndpoint:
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
        name=model_name or "deepseek-chat",
        provider="deepseek",
        base_url=settings.deepseek_base_url,
        api_key=settings.deepseek_api_key or "",
    )


def _stage_title(idx: int, cap_ids: list[str]) -> str:
    if idx == 0:
        return "阶段 01 · 前置准入与基础检测"
    if len(cap_ids) >= 2:
        return f"阶段 {idx + 1:02d} · 并行深度评测"
    return f"阶段 {idx + 1:02d} · 串行核验与收敛"


def _build_initial_stages(layers: list[list[str]], eval_mode: str) -> tuple[list[dict[str, Any]], list[str]]:
    stages: list[dict[str, Any]] = []
    card_states: list[str] = []
    for idx, cap_ids in enumerate(layers):
        items: list[dict[str, Any]] = []
        for cid in cap_ids:
            cap = get_capability(cid)
            cap_name = cap.meta.name if cap else cid
            mode_label = (
                eval_mode
                if (cap and cap.meta.supportsCrossEval)
                else ("沙箱执行" if (cap and cap.meta.usesSandbox) else "静态引擎")
            )
            items.append(
                {
                    "id": cid,
                    "name": cap_name,
                    "mode": mode_label,
                    "status": "pending",
                    "duration": "",
                }
            )
            card_states.append("pending")
        stages.append(
            {
                "id": f"stage-{idx + 1}",
                "stageLabel": f"Stage {idx + 1}",
                "title": _stage_title(idx, cap_ids),
                "modeTag": f"并行 · {len(cap_ids)} 项" if len(cap_ids) >= 2 else "串行 · 单项",
                "status": "pending",
                "summaryText": f"等待执行 0/{len(cap_ids)}",
                "expanded": idx == 0,
                "items": items,
            }
        )
    # Final report synthesis slot in cardStates
    card_states.append("pending")
    return stages, card_states


def _recompute_progress_and_cards(stages: list[dict[str, Any]], report_state: str = "pending") -> tuple[int, list[str]]:
    cards: list[str] = []
    done_units = 0
    total_units = 1  # +1 for final report synthesis
    for st in stages:
        for it in st.get("items", []):
            total_units += 1
            st_val = it.get("status", "pending")
            if st_val == "done":
                done_units += 1
                cards.append("done")
            elif st_val == "running":
                cards.append("running")
            else:
                cards.append("pending")
    if report_state == "done":
        done_units += 1
    cards.append(report_state)
    pct = int(round((done_units / max(1, total_units)) * 100))
    return min(100, pct), cards


def _aggregate_report_sections(results: list[CapabilityResult]) -> tuple[str, str, str]:
    """Synthesize Markdown findings table, per-capability execution summary, and overall gate status."""
    all_findings: list[Finding] = []
    summary_lines: list[str] = []
    has_block_or_error = False
    has_warn = False
    non_skipped_count = 0

    for res in results:
        all_findings.extend(res.findings)
        if res.status != "SKIPPED":
            non_skipped_count += 1
        if res.status in {"BLOCK", "ERROR"}:
            has_block_or_error = True
        elif res.status == "WARN":
            has_warn = True
        summary_lines.append(
            f"- **{res.capability_name}** (`{res.capability_id}`) — `{res.status}` ({_format_duration(res.duration_ms)}): {res.summary}"
        )

    skipped_caps = [r.capability_name for r in results if r.status == "SKIPPED"]

    if all_findings:
        rows = [
            "| 严重级 | 能力 | 位置 | 标题 | 共识/校验 | 建议 |",
            "| :---: | :--- | :--- | :--- | :---: | :--- |",
        ]
        for f in all_findings[:60]:
            loc = (f.file_path or "-").replace("|", "/")
            title = f.title.replace("|", "/").replace("\n", " ")
            sugg = (f.suggestion or f.description or "-").replace("|", "/").replace("\n", " ")[:140]
            rows.append(f"| **{f.severity}** | `{f.capability_id}` | `{loc}` | {title} | {f.consensus} | {sugg} |")
        findings_md = "\n".join(rows)
        if skipped_caps:
            findings_md += (
                f"\n\n> ⚠️ 以下能力未执行（已跳过）：{'、'.join(skipped_caps)}，本次结果未完整覆盖。"
            )
    elif not results or non_skipped_count == 0:
        findings_md = (
            f"本次流水线所有检查项均被跳过（未执行：{'、'.join(skipped_caps) or '无有效检查'}），"
            "未产生有效核验结果，不能作为通过依据。"
        )
    elif skipped_caps:
        findings_md = (
            f"⚠️ 存在未执行的跳过项（{'、'.join(skipped_caps)}），本次评测未完整覆盖，结果不可视为全量通过。"
        )
    else:
        findings_md = "未检出需拦截的高危缺陷，各项核验指标正常。"

    sandbox_md = "\n".join(summary_lines) if summary_lines else "无执行阶段记录。"
    has_skipped = bool(skipped_caps)
    if not results or non_skipped_count == 0:
        overall_gate = "SKIPPED"
    elif has_block_or_error:
        overall_gate = "BLOCK"
    elif has_warn or has_skipped:
        overall_gate = "WARN"
    else:
        overall_gate = "PASS"
    return findings_md, sandbox_md, overall_gate


def create_orchestrated_task_record(
    db: Session,
    *,
    name: str,
    layers: list[list[str]],
    repo_id: str | None = None,
    branch: str = "main",
    commit_sha: str = "",
    driver: str = "人工",
    primary_model: str | None = None,
    candidate_models: list[str] | None = None,
    eval_mode: str = "交叉评测",
    report_template_id: str = "rtpl-1",
    fail_fast: bool = True,
    requirements_text: str = "",
    attachment_ids: list[str] | None = None,
    extra_params: dict[str, Any] | None = None,
) -> TaskRecordDB:
    """Create and persist the initial TaskRecordDB row before launching async execution."""
    clean_layers = [[cid.strip() for cid in layer if cid and cid.strip()] for layer in layers if layer]
    clean_layers = [layer for layer in clean_layers if layer]
    if not clean_layers:
        raise ValueError("编排画布至少需要包含 1 个非空阶段")
    if len(clean_layers) > 12:
        raise ValueError("编排阶段数不能超过 12 层")
    total_caps = sum(len(layer) for layer in clean_layers)
    if total_caps > 36:
        raise ValueError("单次编排的原子能力总数不能超过 36 项")
    unknown_caps = [cid for layer in clean_layers for cid in layer if get_capability(cid) is None]
    if unknown_caps:
        raise ValueError(f"包含未注册的原子能力 ID：{', '.join(sorted(set(unknown_caps)))}")

    repo = db.get(RepoDB, repo_id) if repo_id else db.query(RepoDB).filter(RepoDB.archived == False).first()  # noqa: E712
    resolved_repo_id = repo.id if repo else (repo_id or "adhoc")
    resolved_repo_name = repo.name if repo else "临时评测上下文"
    resolved_branch = branch or (json.loads(repo.branches_json)[0] if repo and repo.branches_json else "main")

    resolved_sha = (commit_sha or "").strip()
    if not resolved_sha and repo:
        # 1. Prefer resolving the real tip commit of the requested branch directly from Local Git
        if repo.type == "Local Git" and repo.address and Path(repo.address).exists() and resolved_branch:
            try:
                from git import Repo as GitRepo

                g_repo = GitRepo(repo.address, search_parent_directories=False)
                try:
                    resolved_sha = g_repo.commit(resolved_branch).hexsha[:7]
                finally:
                    g_repo.close()
            except Exception:
                resolved_sha = ""
        # 2. Fallback to cached commits filtered by requested branch (never cross-substitute another branch's SHA)
        if not resolved_sha and repo.commits_json:
            try:
                commits = json.loads(repo.commits_json)
                if resolved_branch:
                    branch_matched = [c for c in commits if c.get("branch") == resolved_branch]
                    if branch_matched:
                        resolved_sha = str(branch_matched[0].get("sha", ""))
                elif commits:
                    resolved_sha = str(commits[0].get("sha", ""))
            except Exception:
                resolved_sha = ""

    primary_ep = _resolve_model(db, primary_model)
    cand_names = [m for m in (candidate_models or []) if m]
    if not cand_names:
        cand_names = [primary_ep.name]

    default_dir_row = db.get(AppSettingDB, "default_report_dir")
    save_dir = (
        (repo.custom_report_dir if repo and repo.custom_report_dir else None)
        or (default_dir_row.value if default_dir_row and default_dir_row.value else str(settings.default_report_dir))
    )

    task_id = f"task-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
    stages, card_states = _build_initial_stages(clean_layers, eval_mode)
    init_logs = [
        {
            "ts": _now_ts(),
            "level": "INFO",
            "stage": "System",
            "text": (
                f"任务已创建：{len(clean_layers)} 个阶段 / {sum(len(layer) for layer in clean_layers)} 项原子能力，"
                f"模式={eval_mode}，失败熔断={'开启' if fail_fast else '关闭'}。"
            ),
        }
    ]
    checkpoint = {
        "completed_layer_idx": -1,
        "fail_fast": fail_fast,
        "prior_findings": [],
        "results": [],
        "run_config": {
            "repo_id": resolved_repo_id,
            "branch": resolved_branch,
            "commit_sha": resolved_sha,
            "primary_model": primary_ep.name,
            "candidate_models": cand_names,
            "eval_mode": eval_mode,
            "report_template_id": report_template_id,
            "requirements_text": requirements_text,
            "attachment_ids": attachment_ids or [],
            "extra_params": extra_params or {},
        },
    }

    row = TaskRecordDB(
        id=task_id,
        name=(name or "").strip() or f"{resolved_repo_name} · 自主编排评测",
        repo_id=resolved_repo_id,
        repo_name=resolved_repo_name,
        branch=resolved_branch,
        commit_sha=resolved_sha or "HEAD",
        driver="Agent" if driver == "Agent" else "人工",
        status="运行中",
        progress_pct=0,
        created_at=int(time.time() * 1000),
        time_label="刚刚",
        models_label=f"{primary_ep.name} × {' / '.join(cand_names)}",
        save_path=save_dir,
        card_states_json=json.dumps(card_states, ensure_ascii=False),
        stages_json=json.dumps(stages, ensure_ascii=False),
        report_markdown="",
        logs_json=json.dumps(init_logs, ensure_ascii=False),
        layers_json=json.dumps(clean_layers, ensure_ascii=False),
        checkpoint_json=json.dumps(checkpoint, ensure_ascii=False),
        report_path=None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _persist_and_broadcast(
    session_factory: Callable[[], Session],
    task_id: str,
    *,
    stages: list[dict[str, Any]],
    logs: list[dict[str, Any]],
    checkpoint: dict[str, Any],
    status: str = "运行中",
    report_state: str = "pending",
    report_markdown: str | None = None,
    report_path: str | None = None,
    event_type: str = "snapshot",
    extra_event_payload: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Persist current pipeline state to SQLite and broadcast updated TaskRecordOut to SSE subscribers."""
    pct, cards = _recompute_progress_and_cards(stages, report_state=report_state)
    if status in {"已通过", "异常"} and report_state == "done":
        pct = 100

    db = session_factory()
    try:
        row = db.get(TaskRecordDB, task_id)
        if not row:
            return None
        row.status = status
        row.progress_pct = pct
        row.card_states_json = json.dumps(cards, ensure_ascii=False)
        row.stages_json = json.dumps(stages, ensure_ascii=False)
        row.logs_json = json.dumps(logs, ensure_ascii=False)
        row.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False)
        if report_markdown is not None:
            row.report_markdown = report_markdown
        if report_path is not None:
            row.report_path = report_path
        db.commit()
        db.refresh(row)
        out_dict = task_to_out(row).model_dump()
    finally:
        db.close()

    # Always publish the latest full snapshot BEFORE terminal/lifecycle markers (e.g., task_completed)
    # so SSE subscribers receive the 100% final report state before closing the stream.
    task_bus.publish(task_id, "snapshot", out_dict)
    if extra_event_payload:
        task_bus.publish(task_id, event_type, extra_event_payload)
    return out_dict


async def _build_eval_context(
    db: Session,
    task_id: str,
    run_cfg: dict[str, Any],
    prior_findings: list[Finding],
) -> EvalContext:
    """Assemble EvalContext from persisted repository, commit diff, attachments, skills, and models."""
    repo_id = run_cfg.get("repo_id")
    repo = db.get(RepoDB, repo_id) if repo_id else None
    repo_name = repo.name if repo else "adhoc"
    repo_type = repo.type if repo else "Local Git"
    repo_address = repo.address if repo else ""
    branch = str(run_cfg.get("branch") or "main")
    commit_sha = str(run_cfg.get("commit_sha") or "")

    diff_text = ""
    changed_files: list[str] = []
    commit_message = ""
    if repo:
        try:
            diff_info = await get_commit_diff(repo.id, repo.type, repo.address, commit_sha or "HEAD")
            diff_text = diff_info.get("diffText", "")
            changed_files = diff_info.get("changedFiles", [])
            commit_message = diff_info.get("message", "")
            if not commit_sha:
                commit_sha = diff_info.get("sha", "")
        except Exception:
            pass

    req_parts: list[str] = []
    if str(run_cfg.get("requirements_text") or "").strip():
        req_parts.append(str(run_cfg["requirements_text"]).strip())
    att_ids = run_cfg.get("attachment_ids") or []
    if att_ids:
        query = db.query(AttachmentDB).filter(AttachmentDB.id.in_(att_ids))
        if repo:
            query = query.filter(AttachmentDB.repo_id == repo.id)
        for att in query.all():
            if att.extracted_text:
                req_parts.append(f"### Attachment: {att.name}\n{att.extracted_text}")

    skills_instructions: list[str] = []
    for sk in scan_skills():
        p = sk.get("path")
        if p and Path(p).exists():
            with contextlib.suppress(OSError):
                skills_instructions.append(Path(p).read_text(encoding="utf-8", errors="ignore")[:2500])

    primary_ep = _resolve_model(db, run_cfg.get("primary_model"))
    cand_eps = [_resolve_model(db, name) for name in (run_cfg.get("candidate_models") or [])]
    if not cand_eps:
        cand_eps = [primary_ep]

    return EvalContext(
        run_id=task_id,
        repo_id=repo.id if repo else "adhoc",
        repo_name=repo_name,
        repo_type=repo_type,
        repo_address=repo_address,
        branch=branch,
        commit_sha=commit_sha,
        commit_message=commit_message,
        changed_files=changed_files,
        diff_text=diff_text,
        requirements_text="\n\n".join(req_parts),
        skills_instructions=skills_instructions,
        eval_mode="同步评测" if run_cfg.get("eval_mode") == "同步评测" else "交叉评测",
        primary_model=primary_ep,
        candidate_models=cand_eps,
        prior_findings=prior_findings,
        extra_params=run_cfg.get("extra_params") or {},
    )


async def run_orchestrated_task(
    task_id: str,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    timeout_per_cap_sec: float = 120.0,
) -> dict[str, Any] | None:
    """
    Execute (or resume) an orchestrated multi-layer evaluation pipeline for `task_id`.
    Persists state at every capability & stage boundary and streams live SSE updates.
    """
    db = session_factory()
    try:
        row = db.get(TaskRecordDB, task_id)
        if not row:
            return None
        layers: list[list[str]] = json.loads(row.layers_json or "[]")
        stages: list[dict[str, Any]] = json.loads(row.stages_json or "[]")
        logs: list[dict[str, Any]] = json.loads(row.logs_json or "[]")
        checkpoint: dict[str, Any] = json.loads(row.checkpoint_json or "{}")
        save_dir = row.save_path or str(settings.default_report_dir)
        if checkpoint.get("report_pending"):
            # Re-resolve save_dir from latest repo/global settings on resume so a fixed report path takes effect.
            latest_repo = db.get(RepoDB, row.repo_id) if row.repo_id else None
            latest_setting = db.get(AppSettingDB, "default_report_dir")
            refreshed_dir = (
                (latest_repo.custom_report_dir if latest_repo and latest_repo.custom_report_dir else None)
                or (latest_setting.value if latest_setting and latest_setting.value else None)
                or str(settings.default_report_dir)
            )
            if refreshed_dir and refreshed_dir != save_dir:
                save_dir = refreshed_dir
                row.save_path = save_dir
                db.commit()
        repo_name = row.repo_name
        branch = row.branch
        commit_sha = row.commit_sha
        models_label = row.models_label
        run_cfg: dict[str, Any] = checkpoint.get("run_config") or {}
        fail_fast = bool(checkpoint.get("fail_fast", True))
        resume_from = int(checkpoint.get("completed_layer_idx", -1)) + 1
        prior_findings = [Finding.model_validate(f) for f in checkpoint.get("prior_findings") or []]
        all_results = [CapabilityResult.model_validate(r) for r in checkpoint.get("results") or []]
        base_ctx = await _build_eval_context(db, task_id, run_cfg, prior_findings)
    except Exception as exc:
        err_logs = [
            {
                "ts": _now_ts(),
                "level": "ERR",
                "stage": "System",
                "text": f"编排上下文初始化失败：{exc}",
            }
        ]
        return _persist_and_broadcast(
            session_factory,
            task_id,
            stages=[],
            logs=err_logs,
            checkpoint={},
            status="异常",
            report_state="done",
            report_markdown=f"# 任务初始化异常\n\n```\n{exc}\n```",
            event_type="task_completed",
            extra_event_payload={"taskId": task_id, "status": "异常", "error": str(exc)},
        )
    finally:
        db.close()

    report_only_resume = bool(checkpoint.get("report_pending")) and (
        bool(checkpoint.get("fail_fast_triggered")) or resume_from >= len(layers)
    )
    if report_only_resume:
        logs.append(
            {
                "ts": _now_ts(),
                "level": "INFO",
                "stage": "System",
                "text": "从报告落盘失败断点恢复：保留已完成阶段与熔断结果，直接重试报告写入。",
            }
        )
        _persist_and_broadcast(session_factory, task_id, stages=stages, logs=logs, checkpoint=checkpoint, status="运行中")
    elif resume_from > 0:
        checkpoint.pop("fail_fast_triggered", None)
        logs.append(
            {
                "ts": _now_ts(),
                "level": "INFO",
                "stage": "System",
                "text": f"从 SQLite 断点恢复执行：跳过已完成的前 {resume_from} 个阶段，从 Stage {resume_from + 1} 继续。",
            }
        )
        _persist_and_broadcast(session_factory, task_id, stages=stages, logs=logs, checkpoint=checkpoint, status="运行中")

    fail_fast_triggered = bool(checkpoint.get("fail_fast_triggered", False)) if report_only_resume else False
    cancelled = False

    try:
        layer_range = range(0, 0) if report_only_resume else range(resume_from, len(layers))
        for layer_idx in layer_range:
            if task_bus.is_cancelled(task_id):
                cancelled = True
                break

            cap_ids = layers[layer_idx]
            stage_key = f"Stage{layer_idx + 1}"
            st = stages[layer_idx]
            st["status"] = "running"
            st["expanded"] = True
            st["summaryText"] = f"执行中 0/{len(cap_ids)}"
            for it in st["items"]:
                it["status"] = "running"
                it["duration"] = ""

            logs.append(
                {
                    "ts": _now_ts(),
                    "level": "INFO",
                    "stage": stage_key,
                    "text": f"开始执行 {st['title']}（{'并发' if len(cap_ids) >= 2 else '串行'} {len(cap_ids)} 项能力：{', '.join(cap_ids)}）",
                }
            )
            _persist_and_broadcast(
                session_factory,
                task_id,
                stages=stages,
                logs=logs,
                checkpoint=checkpoint,
                status="运行中",
                event_type="stage_started",
                extra_event_payload={"stageIndex": layer_idx, "stageLabel": st["stageLabel"]},
            )

            # Build layer context with accumulated prior findings from previous serial layers
            layer_ctx = base_ctx.model_copy(update={"prior_findings": list(prior_findings)})
            layer_results: list[CapabilityResult] = []
            completed_in_layer = 0

            async def _run_one(
                cid: str,
                item_idx: int,
                *,
                _ctx: EvalContext = layer_ctx,
                _st: dict[str, Any] = st,
                _stage_key: str = stage_key,
                _layer_idx: int = layer_idx,
                _total_in_layer: int = len(cap_ids),
            ) -> CapabilityResult:
                nonlocal completed_in_layer
                res = await execute_capability(cid, _ctx, timeout_sec=timeout_per_cap_sec)
                completed_in_layer += 1
                item = _st["items"][item_idx]
                item["status"] = "done"
                item["duration"] = f"{res.status} · {_format_duration(res.duration_ms)}"
                _st["summaryText"] = f"已完成 {completed_in_layer}/{_total_in_layer}"

                lvl = "PASS" if res.status == "PASS" else ("WARN" if res.status in {"WARN", "SKIPPED"} else "ERR")
                logs.append(
                    {
                        "ts": _now_ts(),
                        "level": lvl,
                        "stage": _stage_key,
                        "text": f"[{res.capability_name}] {res.status} ({_format_duration(res.duration_ms)}) — {res.summary}",
                    }
                )
                for cap_log in res.logs[:6]:
                    logs.append(
                        {
                            "ts": _now_ts(),
                            "level": "INFO",
                            "stage": _stage_key,
                            "text": f"  · {res.capability_id}: {cap_log}",
                        }
                    )
                _persist_and_broadcast(
                    session_factory,
                    task_id,
                    stages=stages,
                    logs=logs,
                    checkpoint=checkpoint,
                    status="运行中",
                    event_type="cap_finished",
                    extra_event_payload={
                        "stageIndex": _layer_idx,
                        "capabilityId": cid,
                        "status": res.status,
                        "durationMs": res.duration_ms,
                    },
                )
                return res

            # Execute all capabilities in this layer truly concurrently
            gathered = await asyncio.gather(*[_run_one(cid, idx) for idx, cid in enumerate(cap_ids)])
            if task_bus.is_cancelled(task_id):
                cancelled = True
                break
            layer_results.extend(gathered)
            all_results.extend(layer_results)

            # Accumulate findings for downstream serial layers (e.g., Fact-Check)
            for r in layer_results:
                prior_findings.extend(r.findings)

            layer_failed = any(r.status in {"BLOCK", "ERROR"} for r in layer_results)
            st["status"] = "done"
            st["summaryText"] = (
                f"已完成 {len(cap_ids)}/{len(cap_ids)}（含拦截项）"
                if layer_failed
                else f"已完成 {len(cap_ids)}/{len(cap_ids)}"
            )

            # Persist checkpoint at the end of every completed layer
            checkpoint["completed_layer_idx"] = layer_idx
            checkpoint["prior_findings"] = [f.model_dump() for f in prior_findings]
            checkpoint["results"] = [r.model_dump() for r in all_results]

            _persist_and_broadcast(
                session_factory,
                task_id,
                stages=stages,
                logs=logs,
                checkpoint=checkpoint,
                status="运行中",
                event_type="stage_finished",
                extra_event_payload={"stageIndex": layer_idx, "failed": layer_failed},
            )

            # Fail-Fast Circuit Breaker: skip remaining stages when a blocker is detected
            if fail_fast and layer_failed and layer_idx < len(layers) - 1:
                fail_fast_triggered = True
                checkpoint["fail_fast_triggered"] = True
                logs.append(
                    {
                        "ts": _now_ts(),
                        "level": "WARN",
                        "stage": "System",
                        "text": f"触发失败熔断（Fail-Fast）：Stage {layer_idx + 1} 检出阻断/异常，跳过后续 {len(layers) - layer_idx - 1} 个阶段并直接汇总报告。",
                    }
                )
                for skipped_idx in range(layer_idx + 1, len(layers)):
                    sk_st = stages[skipped_idx]
                    sk_st["status"] = "pending"
                    sk_st["summaryText"] = "已熔断跳过"
                    for sk_item in sk_st["items"]:
                        sk_item["status"] = "pending"
                        sk_item["duration"] = "已跳过"
                break

    except asyncio.CancelledError:
        cancelled = True
        logs.append(
            {
                "ts": _now_ts(),
                "level": "WARN",
                "stage": "System",
                "text": "任务已被用户手动中止，已完成阶段的断点已保留，可随时从断点续跑。",
            }
        )
    except Exception as exc:
        logs.append(
            {
                "ts": _now_ts(),
                "level": "ERR",
                "stage": "System",
                "text": f"编排执行发生未预期异常：{exc}",
            }
        )
        return _persist_and_broadcast(
            session_factory,
            task_id,
            stages=stages,
            logs=logs,
            checkpoint=checkpoint,
            status="异常",
            report_state="done",
            report_markdown=f"# 编排执行异常\n\n```\n{exc}\n```",
            event_type="task_completed",
            extra_event_payload={"taskId": task_id, "status": "异常", "error": str(exc)},
        )

    if task_bus.is_cancelled(task_id):
        cancelled = True

    # Final Report Synthesis & Persistence (fully fault-isolated so tasks never stall in '运行中')
    findings_md, sandbox_md, overall_gate = _aggregate_report_sections(all_results)
    skipped_caps = [r.capability_name for r in all_results if r.status == "SKIPPED"]
    if cancelled:
        overall_gate = "CANCELLED"
    elif fail_fast_triggered:
        overall_gate = "BLOCK (Fail-Fast)"

    report_md = ""
    try:
        db = session_factory()
        try:
            tpl = db.get(ReportTemplateDB, str(run_cfg.get("report_template_id") or "rtpl-1"))
            template_md = (
                tpl.markdown
                if tpl
                else "# 评测报告\n\n> 仓库：{{ repo_name }} · 分支：{{ branch }} · 提交：{{ commit_sha }}\n\n## 发现汇总\n\n{{ cross_review_findings }}\n\n## 执行摘要\n\n{{ sandbox_results }}\n\n结论：**{{ block_status }}**"
            )
        finally:
            db.close()

        report_md = render_report_markdown(
            template_md,
            {
                "repo_name": repo_name,
                "branch": branch,
                "commit_sha": commit_sha or "HEAD",
                "models": models_label,
                "cross_review_findings": findings_md,
                "sandbox_results": sandbox_md,
                "block_status": overall_gate,
            },
        )
        # Guarantee every report — regardless of template (built-in or custom) — explicitly records
        # the authoritative gate verdict and any skipped capabilities so switching templates never alters conclusions.
        if "{{ block_status }}" not in template_md and "block_status" not in template_md:
            skip_suffix = f"（未执行项：{'、'.join(skipped_caps)}）" if skipped_caps else ""
            report_md = (
                report_md.rstrip()
                + f"\n\n---\n\n> **门禁判定**：**{overall_gate}**{skip_suffix}\n"
            )
        saved_path = persist_report_file(report_md, save_dir, repo_name, commit_sha or "HEAD", task_id)
    except Exception as exc:
        checkpoint["report_pending"] = True
        checkpoint["report_error"] = str(exc)
        checkpoint["gate"] = overall_gate
        checkpoint["skipped_capabilities"] = skipped_caps
        logs.append(
            {
                "ts": _now_ts(),
                "level": "ERR",
                "stage": "System",
                "text": f"报告写入失败（目标目录：{save_dir}）：{exc}。已完成阶段断点已保留，修复报告目录后可点击「断点续跑」重新落盘。",
            }
        )
        return _persist_and_broadcast(
            session_factory,
            task_id,
            stages=stages,
            logs=logs,
            checkpoint=checkpoint,
            status="异常",
            report_state="pending",
            report_markdown=report_md or f"# 报告落盘失败\n\n- 目标目录：`{save_dir}`\n- 错误原因：`{exc}`\n",
            event_type="task_completed",
            extra_event_payload={
                "taskId": task_id,
                "status": "异常",
                "gate": overall_gate,
                "error": str(exc),
            },
        )

    checkpoint.pop("report_pending", None)
    checkpoint.pop("report_error", None)
    checkpoint["gate"] = overall_gate
    checkpoint["skipped_capabilities"] = skipped_caps

    if task_bus.is_cancelled(task_id):
        cancelled = True
        overall_gate = "CANCELLED"
        checkpoint["gate"] = overall_gate

    final_status = (
        "异常"
        if (
            cancelled
            or overall_gate.startswith("BLOCK")
            or overall_gate == "SKIPPED"
            or bool(skipped_caps)
        )
        else "已通过"
    )
    logs.append(
        {
            "ts": _now_ts(),
            "level": "PASS" if final_status == "已通过" else "WARN",
            "stage": "System",
            "text": f"报告汇总完成（门禁结论：{overall_gate}），已落盘至：{saved_path}",
        }
    )

    final_out = _persist_and_broadcast(
        session_factory,
        task_id,
        stages=stages,
        logs=logs,
        checkpoint=checkpoint,
        status=final_status,
        report_state="done",
        report_markdown=report_md,
        report_path=str(saved_path),
        event_type="task_completed",
        extra_event_payload={
            "taskId": task_id,
            "status": final_status,
            "gate": overall_gate,
            "reportPath": str(saved_path),
        },
    )
    return final_out


def recover_orphaned_running_tasks(db: Session) -> int:
    """
    On server startup, transition any SQLite tasks still marked '运行中' (whose in-memory coroutine
    no longer exists after a restart) to '异常' so they never stay stuck and can be resumed.
    """
    orphans = db.query(TaskRecordDB).filter(TaskRecordDB.status == "运行中").all()
    recovered = 0
    for row in orphans:
        if task_bus.is_running(row.id):
            continue
        logs = json.loads(row.logs_json or "[]")
        logs.append(
            {
                "ts": _now_ts(),
                "level": "WARN",
                "stage": "System",
                "text": "检测到服务重启导致任务中断，已完成阶段的断点已保留，可点击「断点续跑」恢复执行。",
            }
        )
        row.status = "异常"
        row.logs_json = json.dumps(logs, ensure_ascii=False)
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def launch_background_task(
    task_id: str,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    timeout_per_cap_sec: float = 120.0,
) -> asyncio.Task[Any]:
    """Schedule orchestrated task execution on the active asyncio event loop."""
    bg = asyncio.create_task(
        run_orchestrated_task(
            task_id,
            session_factory=session_factory,
            timeout_per_cap_sec=timeout_per_cap_sec,
        )
    )
    task_bus.register_run(task_id, bg)
    return bg
