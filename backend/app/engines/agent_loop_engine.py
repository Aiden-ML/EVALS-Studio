"""
White-labeled Agent Loop Engine built on a mature typed Function-Calling framework.

Lazy-loads the underlying agent SDK so FastAPI boots in <1s while providing:
- Strongly-typed Pydantic tool registration (`inspect_repo`, `read_repo_file`, `list_eval_catalog`, `run_eval_pipeline`)
- Automatic `ModelRetry` self-correction on invalid capability IDs or malformed arguments
- Mandatory Completion Verifier (`output_validator`) preventing hallucinated evaluation summaries
- Hard `UsageLimits` step circuit-breaker
- Real-time SSE bridging from Step 3 `orchestrator` directly into the chat stream
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..capabilities.base import ModelEndpoint
from ..capabilities.registry import get_capability, list_capabilities_meta
from ..core.guardrails import redact_secrets, safe_truncate
from ..core.hitl_manager import hitl_manager
from ..core.orchestrator import (
    create_orchestrated_task_record,
    run_orchestrated_task,
    task_bus,
)
from ..models_db import EvalTemplateDB, RepoDB, ReportTemplateDB
from ..services.git_service import get_commit_diff
from ..services.llm_service import normalize_base_url, resolve_effective_api_key


@dataclass
class EvalAgentDeps:
    """Runtime dependencies injected into every typed tool and completion validator."""

    session_factory: Callable[[], Session]
    repo_id: str
    repo_name: str
    repo_type: str
    repo_address: str
    branch: str
    commit_sha: str
    primary_model: ModelEndpoint
    candidate_models: list[ModelEndpoint]
    eval_mode: str = "交叉评测"
    report_template_id: str = "rtpl-1"
    requirements_text: str = ""
    attachment_ids: list[str] = field(default_factory=list)
    skills_instructions: list[str] = field(default_factory=list)
    requires_evaluation: bool = False
    run_id: str = ""
    require_approval: bool = False
    approval_timeout_sec: float = 300.0
    emit: Callable[[str, dict[str, Any]], None] = field(default=lambda _ev, _data: None)
    # Mutable runtime tracking populated when tools execute
    executed_task_id: str | None = None
    executed_task_out: dict[str, Any] | None = None
    tool_trace: list[str] = field(default_factory=list)
    consumed_steering: list[str] = field(default_factory=list)


def _consume_steering_notes(deps: EvalAgentDeps) -> str:
    """Drain any queued mid-run human messages and format them for immediate model visibility."""
    if not deps.run_id:
        return ""
    items = hitl_manager.drain_queued_messages(deps.run_id)
    if not items:
        return ""
    for item in items:
        deps.consumed_steering.append(item.content)
    preview = "；".join(item.content[:80] for item in items)
    deps.emit(
        "thinking",
        {"delta": f"\n[人机队列] 已实时注入 {len(items)} 条人工补充指令：{preview}\n"},
    )
    return hitl_manager.format_steering_injection(items)


def _raise_if_cancelled(deps: EvalAgentDeps) -> None:
    if deps.run_id and hitl_manager.is_cancelled(deps.run_id):
        raise asyncio.CancelledError("Agent run cancelled by user")


async def execute_pipeline_with_live_bridge(
    deps: EvalAgentDeps,
    *,
    layers: list[list[str]],
    task_name: str = "",
    report_template_id: str = "",
    eval_mode: str = "",
    fail_fast: bool = True,
) -> dict[str, Any]:
    """
    Create and execute a real Step 3 orchestrated pipeline (`driver="Agent"`), forwarding
    every live `snapshot` from `task_bus` directly to the active Agent chat SSE emitter.
    """
    db = deps.session_factory()
    try:
        row = create_orchestrated_task_record(
            db,
            name=task_name.strip() or f"{deps.repo_name} · Agent 编排评测",
            layers=layers,
            repo_id=deps.repo_id,
            branch=deps.branch,
            commit_sha=deps.commit_sha,
            driver="Agent",
            primary_model=deps.primary_model.name,
            candidate_models=[m.name for m in deps.candidate_models] or [deps.primary_model.name],
            eval_mode="同步评测" if (eval_mode or deps.eval_mode) == "同步评测" else "交叉评测",
            report_template_id=report_template_id or deps.report_template_id or "rtpl-1",
            fail_fast=fail_fast,
            requirements_text=deps.requirements_text,
            attachment_ids=deps.attachment_ids,
        )
        task_id = row.id
    finally:
        db.close()

    queue = task_bus.subscribe(task_id)
    stop_forwarding = asyncio.Event()

    async def _forward_live_stages() -> None:
        while not stop_forwarding.is_set():
            try:
                packet = await asyncio.wait_for(queue.get(), timeout=0.25)
                if packet.get("event") == "snapshot":
                    snap = packet.get("data") or {}
                    deps.emit(
                        "stages",
                        {
                            "taskId": task_id,
                            "stages": snap.get("stages") or [],
                            "pixelStates": snap.get("cardStates") or [],
                            "task": snap,
                        },
                    )
            except TimeoutError:
                continue

    forwarder = asyncio.create_task(_forward_live_stages())
    pipeline_task = asyncio.create_task(
        run_orchestrated_task(task_id, session_factory=deps.session_factory)
    )
    task_bus.register_run(task_id, pipeline_task)
    if deps.run_id:
        hitl_manager.bind_active_task(deps.run_id, task_id)
    final_out: dict[str, Any] | None = None
    cancelled_externally = False
    try:
        final_out = await pipeline_task
        cancelled_externally = bool(
            task_bus.is_cancelled(task_id)
            or (
                final_out
                and final_out.get("status") == "异常"
                and (
                    "CANCELLED" in str(final_out.get("reportMarkdown") or "")
                    or any("任务已被用户手动中止" in str(lg.get("text") or "") for lg in (final_out.get("logs") or []))
                )
            )
        )
    except asyncio.CancelledError:
        task_bus.request_cancel(task_id)
        if not pipeline_task.done():
            pipeline_task.cancel()
        await asyncio.gather(pipeline_task, return_exceptions=True)
        raise
    finally:
        if deps.run_id:
            hitl_manager.bind_active_task(deps.run_id, None)
        stop_forwarding.set()
        await asyncio.gather(forwarder, return_exceptions=True)
        task_bus.unsubscribe(task_id, queue)

    deps.executed_task_id = task_id
    deps.executed_task_out = final_out
    if final_out:
        deps.emit(
            "stages",
            {
                "taskId": task_id,
                "stages": final_out.get("stages") or [],
                "pixelStates": final_out.get("cardStates") or [],
                "task": final_out,
            },
        )
    if cancelled_externally:
        if deps.run_id:
            hitl_manager.cancel_run(deps.run_id)
        raise asyncio.CancelledError("任务已在任务中心被用户手动停止")
    return final_out or {}


def _build_system_prompt(deps: EvalAgentDeps) -> str:
    caps = list_capabilities_meta()
    cap_lines = [f"- `{c.id}` ({c.category}): {c.name} — {c.description}" for c in caps]
    parts = [
        "你是 EVALS-Studio 的自动化软件与 AI 应用评测 Agent。",
        "你的职责是结合用户指令、绑定代码仓库变更（Commit/Diff）、上传文档与工作区 Skill 规范，",
        "自主查证代码上下文并调度最合适的评测流水线，最终输出客观、可追溯的中文 Markdown 结论。",
        "",
        "## 工作铁律",
        "1. 严禁凭空编造任何代码内容、漏洞、指标或测试结果。",
        "2. 当用户意图涉及测试、评测、审阅、安全扫描、契约检查、并发/性能验证或 AI 质量评估时，"
        "你**必须**先调用 `run_eval_pipeline` 工具执行真实评测流水线，拿到真实回执后才能总结输出。",
        "3. `run_eval_pipeline` 的 `layers` 为二维数组（外层严格串行、内层并发）。"
        "建议第 1 层放静态/安全/供应链快速能力，第 2 层放深度审阅/黑盒/集成/AI 能力，第 3 层放 Fact-Check 或需求验收收敛。",
        "4. 若用户只是询问代码改动或仓内逻辑（不需要跑评测），调用 `inspect_repo` / `read_repo_file` 查证后直接回答即可。",
        "",
        f"## 当前绑定仓库\n- 名称：{deps.repo_name} ({deps.repo_type})\n- 分支：{deps.branch}\n- 快照：#{deps.commit_sha or 'HEAD'}",
        "",
        "## 可用 18 项原子评测能力",
        *cap_lines,
    ]
    if deps.skills_instructions:
        parts.append("\n## 本次生效的附加 Skill 规范")
        parts.append(safe_truncate("\n\n".join(deps.skills_instructions), 3000))
    if deps.requirements_text:
        parts.append("\n## 本次上传的需求/规格文档正文")
        parts.append(safe_truncate(deps.requirements_text, 4000))
    return "\n".join(parts)


def _create_eval_agent(model: Any, deps: EvalAgentDeps):
    """Lazily construct the typed pydantic-ai Agent with tools and completion validator."""
    from pydantic_ai import Agent, ModelRetry, RunContext

    agent: Agent[EvalAgentDeps, str] = Agent(
        model=model,
        deps_type=EvalAgentDeps,
        output_type=str,
        system_prompt=_build_system_prompt(deps),
        retries=2,
    )

    @agent.tool
    async def inspect_repo(ctx: RunContext[EvalAgentDeps], commit_sha: str = "") -> str:
        """查看当前仓库的分支列表、最近 5 条提交记录以及指定提交（默认最新提交）的真实 Git Diff。"""
        d = ctx.deps
        _raise_if_cancelled(d)
        target_sha = commit_sha.strip() or d.commit_sha or "HEAD"
        d.tool_trace.append(f"inspect_repo({target_sha})")
        d.emit("thinking", {"delta": f"\n[工具] inspect_repo：正在拉取 {d.repo_name} #{target_sha} 的变更 Diff...\n"})

        db = d.session_factory()
        try:
            repo = db.get(RepoDB, d.repo_id) if d.repo_id else None
            branches = json.loads(repo.branches_json) if repo and repo.branches_json else [d.branch]
            commits = json.loads(repo.commits_json)[:5] if repo and repo.commits_json else []
        finally:
            db.close()

        diff_summary = "(当前未绑定可读取的本地仓库或远端 Diff 不可用)"
        if d.repo_address:
            try:
                diff_info = await get_commit_diff(d.repo_id, d.repo_type, d.repo_address, target_sha)
                changed = diff_info.get("changedFiles") or []
                diff_text = redact_secrets(str(diff_info.get("diffText") or ""))
                diff_summary = (
                    f"提交 #{diff_info.get('sha', target_sha)} | 作者: {diff_info.get('author', '')} | "
                    f"说明: {diff_info.get('message', '')}\n"
                    f"变更文件 ({len(changed)}): {', '.join(changed[:25])}\n"
                    f"Diff 片段:\n{safe_truncate(diff_text, 4500)}"
                )
            except Exception as exc:
                diff_summary = f"读取提交 Diff 失败: {exc}"

        commit_lines = [f"- #{c.get('sha', '')} ({c.get('branch', '')}) {c.get('message', '')}" for c in commits]
        steering_note = _consume_steering_notes(d)
        return (
            f"仓库: {d.repo_name} | 分支: {', '.join(branches[:10])}\n"
            f"最近提交:\n" + ("\n".join(commit_lines) or "- (无)") + "\n\n" + diff_summary + steering_note
        )

    @agent.tool
    async def read_repo_file(
        ctx: RunContext[EvalAgentDeps],
        relative_path: str,
        start_line: int = 1,
        end_line: int = 120,
    ) -> str:
        """只读读取当前本地仓库内指定相对路径文件的代码片段（带路径穿越防护）。"""
        d = ctx.deps
        _raise_if_cancelled(d)
        d.tool_trace.append(f"read_repo_file({relative_path}:{start_line}-{end_line})")
        d.emit("thinking", {"delta": f"[工具] read_repo_file：读取 {relative_path} (L{start_line}-L{end_line})...\n"})

        if d.repo_type != "Local Git" or not d.repo_address:
            raise ModelRetry("当前仓库不是本地 Git 仓库，无法读取本地文件，请改用 inspect_repo 查看提交 Diff。")

        root = Path(d.repo_address).resolve()
        rel_clean = relative_path.lstrip("/\\").replace("\\", "/")
        target = (root / rel_clean).resolve()
        if not target.is_relative_to(root):
            raise ModelRetry(f"安全拦截：路径 '{relative_path}' 超出仓库根目录范围，请提供仓库内相对路径。")

        pinned_sha = (d.commit_sha or "").strip()
        if pinned_sha and (root / ".git").exists():
            if pinned_sha.startswith("-"):
                raise ModelRetry(f"非法提交引用 '{pinned_sha}'。")
            try:
                from git import Repo as GitRepo

                g_repo = GitRepo(str(root), search_parent_directories=False)
                try:
                    commit_obj = g_repo.commit(pinned_sha)
                    posix_rel = target.relative_to(root).as_posix()
                    blob = commit_obj.tree / posix_rel
                    raw_text = blob.data_stream.read().decode("utf-8", errors="ignore")
                finally:
                    g_repo.close()
            except KeyError as exc:
                raise ModelRetry(
                    f"文件 '{relative_path}' 在锁定提交 #{pinned_sha} 中不存在，请先通过 inspect_repo 确认路径。"
                ) from exc
            except Exception as exc:
                raise ModelRetry(
                    f"无法从锁定提交 #{pinned_sha} 读取文件 '{relative_path}'：{exc}"
                ) from exc
            lines = raw_text.splitlines()
        else:
            if not target.exists() or not target.is_file():
                raise ModelRetry(f"文件 '{relative_path}' 不存在，请先通过 inspect_repo 确认正确的文件路径。")
            lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
        s = max(1, start_line)
        e = min(len(lines), max(s, min(end_line, s + 160)))
        snippet = "\n".join(f"{idx}: {lines[idx - 1]}" for idx in range(s, e + 1))
        steering_note = _consume_steering_notes(d)
        return (
            f"文件 {relative_path} (L{s}-L{e} / 共 {len(lines)} 行):\n"
            f"{redact_secrets(safe_truncate(snippet, 5000))}{steering_note}"
        )

    @agent.tool
    async def list_eval_catalog(ctx: RunContext[EvalAgentDeps]) -> str:
        """查询当前工作台所有可用的 18 项原子评测能力、已启用评测模板与报告模板。"""
        d = ctx.deps
        _raise_if_cancelled(d)
        d.tool_trace.append("list_eval_catalog()")
        caps = list_capabilities_meta()
        db = d.session_factory()
        try:
            eval_tpls = db.query(EvalTemplateDB).filter(EvalTemplateDB.enabled == True).all()  # noqa: E712
            rep_tpls = db.query(ReportTemplateDB).filter(ReportTemplateDB.enabled == True).all()  # noqa: E712
        finally:
            db.close()
        cap_list = [f"{c.id}: {c.name} ({c.category})" for c in caps]
        tpl_list = [f"{t.id}: {t.name} layers={t.layers_json}" for t in eval_tpls]
        rep_list = [f"{r.id}: {r.name}" for r in rep_tpls]
        steering_note = _consume_steering_notes(d)
        return (
            "可用原子能力:\n" + "\n".join(cap_list)
            + "\n\n已启用评测模板:\n" + ("\n".join(tpl_list) or "(无)")
            + "\n\n已启用报告模板:\n" + ("\n".join(rep_list) or "(无)")
            + steering_note
        )

    @agent.tool
    async def run_eval_pipeline(
        ctx: RunContext[EvalAgentDeps],
        layers: list[list[str]],
        task_name: str = "",
        report_template_id: str = "",
        eval_mode: str = "交叉评测",
        fail_fast: bool = False,
    ) -> str:
        """
        调用 EVALS-Studio 分层编排引擎真实执行多阶段评测流水线。
        layers 为二维能力 ID 数组（如 [["cap-lint", "cap-sca"], ["cap-dual"]]），外层串行、内层并发。
        """
        d = ctx.deps
        _raise_if_cancelled(d)
        clean_layers = [[cid.strip() for cid in layer if cid and cid.strip()] for layer in layers if layer]
        clean_layers = [layer for layer in clean_layers if layer]
        if not clean_layers:
            raise ModelRetry("layers 不能为空，请至少传入 1 个包含合法能力 ID 的阶段。")
        invalid = [cid for layer in clean_layers for cid in layer if get_capability(cid) is None]
        if invalid:
            raise ModelRetry(
                f"包含未注册的原子能力 ID: {', '.join(sorted(set(invalid)))}。"
                "请仅使用系统提示中列出的 18 项合法能力 ID 重新调用 run_eval_pipeline。"
            )

        approval_note = ""
        if d.require_approval and d.run_id:
            d.emit(
                "thinking",
                {
                    "delta": (
                        f"\n[人工审批门禁] 已暂停等待人工确认执行计划：{json.dumps(clean_layers, ensure_ascii=False)}...\n"
                    )
                },
            )
            gate = await hitl_manager.request_approval(
                d.run_id,
                action_type="run_eval_pipeline",
                title=task_name.strip() or f"{d.repo_name} · 评测流水线审批",
                summary=f"计划启动 {len(clean_layers)} 阶段 / {sum(len(x) for x in clean_layers)} 项原子能力（模式：{eval_mode or d.eval_mode}）",
                payload={
                    "layers": clean_layers,
                    "taskName": task_name.strip() or f"{d.repo_name} · Agent 编排评测",
                    "evalMode": eval_mode or d.eval_mode,
                    "failFast": fail_fast,
                    "reportTemplateId": report_template_id or d.report_template_id,
                },
                timeout_sec=d.approval_timeout_sec,
            )
            if gate.status == "cancelled":
                raise asyncio.CancelledError("人工中止了本次评测执行")
            if gate.status != "approved":
                reason = gate.decision_note or ("审批超时" if gate.status == "timeout" else "人工驳回")
                d.emit("thinking", {"delta": f"[人工审批门禁] 执行计划被驳回：{reason}\n"})
                raise ModelRetry(
                    f"人工审批未通过（状态：{gate.status}，人工意见：{reason}）。"
                    "请严格遵循人工意见调整编排方案后重新申请执行，或在不需重跑时直接回复说明。"
                )
            if gate.edited_layers:
                edited_clean = [[cid.strip() for cid in ly if cid and cid.strip()] for ly in gate.edited_layers if ly]
                edited_clean = [ly for ly in edited_clean if ly]
                if edited_clean and all(get_capability(cid) is not None for ly in edited_clean for cid in ly):
                    clean_layers = edited_clean
            if gate.decision_note:
                approval_note = f"\n- 人工审批备注：{gate.decision_note}"
            d.emit(
                "thinking",
                {"delta": f"[人工审批门禁] 已批准执行：{json.dumps(clean_layers, ensure_ascii=False)}{approval_note}\n"},
            )

        d.tool_trace.append(f"run_eval_pipeline({clean_layers})")
        d.emit(
            "thinking",
            {
                "delta": (
                    f"\n[工具] run_eval_pipeline：已规划 {len(clean_layers)} 阶段流水线 "
                    f"{json.dumps(clean_layers, ensure_ascii=False)}，正在启动微内核编排器...\n"
                )
            },
        )
        final_out = await execute_pipeline_with_live_bridge(
            d,
            layers=clean_layers,
            task_name=task_name,
            report_template_id=report_template_id or d.report_template_id,
            eval_mode=eval_mode or d.eval_mode,
            fail_fast=fail_fast,
        )
        _raise_if_cancelled(d)
        report_md = str(final_out.get("reportMarkdown") or "")
        steering_note = _consume_steering_notes(d)
        return (
            f"评测流水线执行完毕！\n"
            f"- 任务 ID: {final_out.get('id')}\n"
            f"- 最终状态: {final_out.get('status')} (进度 {final_out.get('progressPct')}%)\n"
            f"- 落盘报告路径: {final_out.get('reportPath') or final_out.get('savePath')}{approval_note}\n"
            f"- 报告内容摘要:\n{safe_truncate(report_md, 4500)}{steering_note}"
        )

    @agent.output_validator
    async def validate_completion(ctx: RunContext[EvalAgentDeps], output: str) -> str:
        """Mandatory Completion Verifier + late-arrival HITL Steering Queue drain."""
        _raise_if_cancelled(ctx.deps)
        late_steering = _consume_steering_notes(ctx.deps)
        if late_steering:
            raise ModelRetry(
                "在即将输出最终结果前收到人工实时插队补充指令，请立即响应以下要求（如需补跑评测请继续调用工具），"
                f"然后输出更新后的完整总结：{late_steering}"
            )
        if ctx.deps.requires_evaluation and not ctx.deps.executed_task_id:
            ctx.deps.emit(
                "thinking",
                {"delta": "\n[门禁校验] 拦截未执行评测工具的提前结束请求，正在要求 Agent 先运行真实评测流水线...\n"},
            )
            raise ModelRetry(
                "完成门禁拒绝：当前用户意图需要真实评测/审计/扫描，但你尚未调用 `run_eval_pipeline`。"
                "严禁凭空编造结论，请先调用 `run_eval_pipeline` 执行对应的原子能力，再基于真实回执总结。"
            )
        cleaned = (output or "").strip()
        if not cleaned:
            raise ModelRetry("最终回复不能为空，请基于真实工具观测输出清晰的中文 Markdown 结论。")
        return cleaned

    return agent


def _build_openai_compatible_model(endpoint: ModelEndpoint) -> Any:
    """Build a pydantic-ai OpenAIChatModel wired to the user's configured provider endpoint."""
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    resolved_base = normalize_base_url(endpoint.provider, endpoint.base_url)
    effective_key = resolve_effective_api_key(endpoint.provider, endpoint.api_key)
    if not effective_key:
        raise RuntimeError(f"模型 {endpoint.name} 未配置有效 API Key，请先在「模型配置」中补充密钥。")

    provider = OpenAIProvider(base_url=resolved_base, api_key=effective_key)
    return OpenAIChatModel(endpoint.name, provider=provider)


async def run_autonomous_agent_loop(
    *,
    user_prompt: str,
    history_messages: list[dict[str, Any]],
    deps: EvalAgentDeps,
    max_requests: int = 8,
    model_override: Any = None,
) -> dict[str, Any]:
    """
    Execute the typed Agent Loop with automatic tool calling, ModelRetry self-correction,
    Completion Verifier gate, and hard UsageLimits.
    """
    from pydantic_ai import UsageLimits

    model = model_override if model_override is not None else _build_openai_compatible_model(deps.primary_model)
    agent = _create_eval_agent(model, deps)

    # Compact recent conversation context (last 4 turns) so multi-turn follow-ups stay coherent
    context_lines: list[str] = []
    for msg in history_messages[-6:]:
        role = "用户" if msg.get("role") == "user" else "助手"
        body = safe_truncate(str(msg.get("content") or ""), 500)
        if body:
            context_lines.append(f"[{role}] {body}")
    full_prompt = (
        ("【近期对话上下文】\n" + "\n".join(context_lines) + "\n\n【当前用户指令】\n" + user_prompt)
        if context_lines
        else user_prompt
    )

    result = await agent.run(
        redact_secrets(full_prompt),
        deps=deps,
        usage_limits=UsageLimits(request_limit=max_requests),
        model_settings={"max_tokens": 4096, "temperature": 0.2},
    )

    # Extract any native ThinkingPart blocks emitted by reasoning models (e.g., DeepSeek)
    model_thoughts: list[str] = []
    try:
        for msg in result.all_messages():
            for part in getattr(msg, "parts", []) or []:
                if getattr(part, "part_kind", "") == "thinking" and getattr(part, "content", ""):
                    model_thoughts.append(str(part.content).strip())
    except Exception:
        pass

    return {
        "answer": str(result.output or "").strip(),
        "model_thoughts": "\n\n".join(model_thoughts),
        "task_id": deps.executed_task_id,
        "task_out": deps.executed_task_out,
        "tool_trace": list(deps.tool_trace),
        "consumed_steering": list(deps.consumed_steering),
    }
