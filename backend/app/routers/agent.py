"""Unified Agent Chat SSE endpoint combining L1 Deterministic Router, Step 3 Orchestrator, and Agent Loop."""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from ..capabilities.base import ModelEndpoint
from ..capabilities.registry import get_capability
from ..config import settings
from ..core.agent_router import parse_agent_request
from ..core.guardrails import safe_truncate
from ..core.hitl_manager import hitl_manager
from ..database import get_db
from ..engines.agent_loop_engine import (
    EvalAgentDeps,
    execute_pipeline_with_live_bridge,
    run_autonomous_agent_loop,
)
from ..models_db import AttachmentDB, ConversationDB, ModelConfigDB, RepoDB
from ..services.llm_service import chat_completion

router = APIRouter(prefix="/api/agent", tags=["agent"])


class AgentChatIn(BaseModel):
    conversationId: str
    repoId: str | None = None
    message: str = ""
    modelName: str | None = None
    attachmentIds: list[str] = Field(default_factory=list)
    attachmentsMeta: list[dict[str, Any]] = Field(default_factory=list)
    branch: str = ""
    commitSha: str = ""
    requireApproval: bool = False


class SteeringEnqueueIn(BaseModel):
    message: str


class ApprovalDecisionIn(BaseModel):
    approvalId: str
    decision: Literal["approve", "reject"]
    note: str = ""
    editedLayers: list[list[str]] | None = None


def _sse_frame(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _resolve_models(db: Session, requested_primary: str | None, candidate_names: list[str] | None = None) -> tuple[ModelEndpoint, list[ModelEndpoint]]:
    enabled = (
        db.query(ModelConfigDB)
        .filter(ModelConfigDB.enabled == True)  # noqa: E712
        .order_by(ModelConfigDB.created_at.asc())
        .all()
    )

    def _to_ep(row: ModelConfigDB) -> ModelEndpoint:
        return ModelEndpoint(
            name=row.name,
            provider=row.provider,
            base_url=row.base_url,
            api_key=row.api_key,
        )

    primary: ModelEndpoint | None = None
    if requested_primary:
        found = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.name == requested_primary, ModelConfigDB.enabled == True)  # noqa: E712
            .order_by(ModelConfigDB.created_at.asc())
            .first()
        )
        if found:
            primary = _to_ep(found)
    if primary is None and enabled:
        primary = _to_ep(enabled[0])
    if primary is None:
        primary = ModelEndpoint(
            name=requested_primary or "deepseek-chat",
            provider="deepseek",
            base_url=settings.deepseek_base_url,
            api_key=settings.deepseek_api_key or "",
        )

    cands: list[ModelEndpoint] = []
    for cname in candidate_names or []:
        row = (
            db.query(ModelConfigDB)
            .filter(ModelConfigDB.name == cname, ModelConfigDB.enabled == True)  # noqa: E712
            .order_by(ModelConfigDB.created_at.asc())
            .first()
        )
        if row:
            cands.append(_to_ep(row))
    if not cands:
        if len(enabled) > 1:
            second = next((r for r in enabled if r.name != primary.name), enabled[0])
            cands = [_to_ep(second)]
        else:
            cands = [primary]
    return primary, cands


def _build_report_card(task_out: dict[str, Any] | None) -> dict[str, Any] | None:
    if not task_out:
        return None
    status = str(task_out.get("status") or "已通过")
    gate = str(task_out.get("gate") or "").strip()
    report_md = str(task_out.get("reportMarkdown") or "")
    stages = task_out.get("stages") or []
    all_items = [it for st in stages for it in (st.get("items") or [])]

    skipped_caps: list[str] = list(task_out.get("skippedCapabilities") or [])
    if not skipped_caps and all_items:
        skipped_caps = [
            str(it.get("name") or it.get("id") or "未命名能力")
            for it in all_items
            if str(it.get("duration") or "").startswith("SKIPPED")
        ]
    all_skipped = bool(all_items) and all(
        str(it.get("duration") or "").startswith("SKIPPED") for it in all_items
    )
    is_cancelled = (
        gate == "CANCELLED"
        or "CANCELLED" in report_md
        or any("任务已被用户手动中止" in str(lg.get("text") or "") for lg in (task_out.get("logs") or []))
    )

    # Derive verdict strictly from structured gate & execution results — never dependent on report template text.
    if is_cancelled:
        verdict = "CANCELLED 已中止"
    elif gate == "SKIPPED" or all_skipped:
        verdict = "SKIPPED 未执行"
    elif gate.startswith("BLOCK"):
        verdict = "BLOCK 拦截"
    elif gate == "WARN" or bool(skipped_caps):
        verdict = "WARN 关注"
    elif status == "异常":
        verdict = "BLOCK 拦截"
    else:
        verdict = "PASS 通过"

    cap_count = len(all_items)
    skip_prefix = (
        f"未执行项：{'、'.join(skipped_caps)}（跳过未验证，不可视为全量通过）；"
        if skipped_caps
        else ""
    )
    return {
        "title": str(task_out.get("name") or "自动化评测报告"),
        "summary": (
            f"{skip_prefix}共完成 {len(stages)} 阶段 / {cap_count} 项原子能力评测，"
            f"报告已落盘至 {task_out.get('reportPath') or task_out.get('savePath') or '本地目录'}。点击查看完整报告与日志。"
        ),
        "verdict": verdict,
        "taskId": str(task_out.get("id") or ""),
    }


def _persist_conversation_messages(
    session_factory,
    conv_id: str,
    *,
    user_msg: dict[str, Any],
    assistant_msg: dict[str, Any],
    new_title: str | None = None,
) -> None:
    db = session_factory()
    try:
        conv = db.get(ConversationDB, conv_id)
        if not conv:
            return
        msgs = json.loads(conv.messages_json or "[]")
        msgs.append(user_msg)
        msgs.append(assistant_msg)
        conv.messages_json = json.dumps(msgs, ensure_ascii=False)
        if new_title:
            conv.title = new_title
        conv.updated_at_label = "刚刚"
        conv.updated_at = int(time.time() * 1000)
        db.commit()
    finally:
        db.close()


@router.post("/chat/stream")
async def stream_agent_chat(body: AgentChatIn, db: Session = Depends(get_db)):
    if not body.message.strip() and not body.attachmentIds:
        raise HTTPException(status_code=400, detail="消息内容与附件不能同时为空")

    conv = db.get(ConversationDB, body.conversationId)
    if not conv:
        raise HTTPException(status_code=404, detail="对话不存在")

    resolved_repo_id = body.repoId or conv.repo_id
    repo = db.get(RepoDB, resolved_repo_id) if resolved_repo_id else None
    repo_name = repo.name if repo else "EVALS-Studio"
    repo_type = repo.type if repo else "Local Git"
    repo_address = repo.address if repo else ""
    branch = body.branch or (json.loads(repo.branches_json)[0] if repo and repo.branches_json else "main")

    # Enforce strict repository ownership for attachments so cross-repo attachments are never silently dropped
    effective_repo_id = repo.id if repo else resolved_repo_id
    if body.attachmentIds and effective_repo_id:
        foreign = (
            db.query(AttachmentDB)
            .filter(AttachmentDB.id.in_(body.attachmentIds), AttachmentDB.repo_id != effective_repo_id)
            .all()
        )
        if foreign:
            names = ", ".join(a.name for a in foreign[:3])
            raise HTTPException(
                status_code=400,
                detail=f"附件不属于当前仓库，无法跨仓库使用：{names}",
            )

    # 1. L1 Deterministic Hard Router (0ms, zero LLM hallucination)
    intent = parse_agent_request(
        db,
        user_text=body.message,
        repo_id=repo.id if repo else resolved_repo_id,
        attachment_ids=body.attachmentIds,
        explicit_branch=branch,
        explicit_commit_sha=body.commitSha,
    )
    branch = intent.branch or branch

    tpl = intent.matched_eval_template
    requested_model = (
        tpl.primary_model
        if (tpl and not tpl.inherit_chat_model and tpl.primary_model)
        else body.modelName
    )
    primary_ep, cand_eps = _resolve_models(
        db,
        requested_model,
        tpl.candidate_models if tpl else None,
    )

    history_msgs = json.loads(conv.messages_json or "[]")
    auto_title = (body.message.strip() or "附件评测对话")[:18] if len(history_msgs) == 0 else None

    now_hhmm = datetime.now().strftime("%H:%M")
    user_msg_dict: dict[str, Any] = {
        "id": f"u-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}",
        "role": "user",
        "content": body.message.strip() or "（请基于上传文档执行评测）",
        "timestamp": now_hhmm,
        "attachments": body.attachmentsMeta or [],
    }
    agent_msg_id = f"a-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}"
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind())

    async def _sse_generator() -> AsyncGenerator[str, None]:
        t0 = time.perf_counter()
        out_queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

        thinking_chunks: list[str] = []
        latest_stages: list[dict[str, Any]] = []
        latest_pixels: list[str] = []
        final_task_out: dict[str, Any] | None = None

        def _emit(ev: str, data: dict[str, Any]) -> None:
            nonlocal latest_stages, latest_pixels, final_task_out
            if ev == "thinking" and data.get("delta"):
                thinking_chunks.append(str(data["delta"]))
            elif ev == "stages":
                latest_stages = data.get("stages") or latest_stages
                latest_pixels = data.get("pixelStates") or latest_pixels
                if data.get("task"):
                    final_task_out = data["task"]
            out_queue.put_nowait((ev, data))

        run_session = hitl_manager.start_session(
            conversation_id=body.conversationId,
            require_approval=body.requireApproval,
            emit=_emit,
        )
        run_id = run_session.run_id

        deps = EvalAgentDeps(
            session_factory=session_factory,
            repo_id=repo.id if repo else (resolved_repo_id or "adhoc"),
            repo_name=repo_name,
            repo_type=repo_type,
            repo_address=repo_address,
            branch=branch,
            commit_sha=intent.commit_sha,
            primary_model=primary_ep,
            candidate_models=cand_eps,
            eval_mode=tpl.eval_mode if tpl else "交叉评测",
            report_template_id=intent.report_template_id,
            requirements_text=intent.requirements_text,
            attachment_ids=body.attachmentIds,
            skills_instructions=intent.skills_instructions,
            requires_evaluation=intent.requires_evaluation,
            run_id=run_id,
            require_approval=body.requireApproval,
            emit=_emit,
        )

        async def _worker() -> None:
            nonlocal final_task_out
            try:
                # Emit L1 deterministic routing trace first
                for note in intent.routing_notes:
                    _emit("thinking", {"delta": f"[L1 路由] {note}\n"})

                answer_md = ""
                if intent.route_mode == "fixed_template" and tpl is not None:
                    # ---- PATH A: Deterministic Fixed-Template Execution ----
                    effective_layers = tpl.layers
                    approval_rejected_note = ""
                    if body.requireApproval:
                        _emit(
                            "thinking",
                            {"delta": f"[人工审批门禁] 等待人工确认固定模板「{tpl.name}」执行计划...\n"},
                        )
                        gate = await hitl_manager.request_approval(
                            run_id,
                            action_type="run_eval_pipeline",
                            title=f"{tpl.name} · 固定模板执行审批",
                            summary=f"计划按固定模板启动 {len(tpl.layers)} 阶段 / {sum(len(x) for x in tpl.layers)} 项原子能力",
                            payload={
                                "layers": tpl.layers,
                                "taskName": f"{tpl.name} · Agent 执行",
                                "evalMode": tpl.eval_mode,
                                "failFast": False,
                                "reportTemplateId": intent.report_template_id,
                            },
                        )
                        if gate.status == "cancelled":
                            raise asyncio.CancelledError("人工中止了本次固定模板执行")
                        if gate.status != "approved":
                            approval_rejected_note = gate.decision_note or "人工驳回本次执行计划"
                        elif gate.edited_layers:
                            effective_layers = gate.edited_layers

                    if approval_rejected_note:
                        answer_md = f"已根据人工审批意见取消执行模板 **「{tpl.name}」**。\n\n- 驳回原因：{approval_rejected_note}"
                    else:
                        _emit(
                            "thinking",
                            {
                                "delta": (
                                    f"[固定编排] 严格按模板「{tpl.name}」顺序启动 {len(effective_layers)} 阶段流水线，"
                                    f"主控模型 {primary_ep.name}，输出模板「{intent.report_template_name or tpl.bound_report_template_id}」。\n"
                                )
                            },
                        )
                        final_task_out = await execute_pipeline_with_live_bridge(
                            deps,
                            layers=effective_layers,
                            task_name=f"{tpl.name} · Agent 执行",
                            report_template_id=intent.report_template_id,
                            eval_mode=tpl.eval_mode,
                            fail_fast=False,
                        )
                        if hitl_manager.is_cancelled(run_id):
                            raise asyncio.CancelledError("Agent run cancelled by user")

                        queued_notes = hitl_manager.drain_queued_messages(run_id)
                        extra_steering = hitl_manager.format_steering_injection(queued_notes)
                        if queued_notes:
                            _emit(
                                "thinking",
                                {"delta": f"\n[人机队列] 已在总结阶段注入 {len(queued_notes)} 条人工补充指令。\n"},
                            )

                        # Synthesize concise grounded summary via LLM (falls back cleanly to report excerpt)
                        report_md = str((final_task_out or {}).get("reportMarkdown") or "")
                        llm_res = await chat_completion(
                            model_name=primary_ep.name,
                            provider=primary_ep.provider,
                            api_key=primary_ep.api_key,
                            base_url=primary_ep.base_url,
                            messages=[
                                {
                                    "role": "system",
                                    "content": "你是 EVALS-Studio 评测总结助手。请仅基于下方真实评测报告输出简洁、客观的中文 Markdown 核心结论与优先修复建议，严禁编造未出现的缺陷。",
                                },
                                {
                                    "role": "user",
                                    "content": f"用户指令：{body.message}{extra_steering}\n\n真实评测报告：\n{safe_truncate(report_md, 5000)}",
                                },
                            ],
                            temperature=0.15,
                            max_tokens=2048,
                        )
                        if llm_res["ok"] and llm_res["content"].strip():
                            if llm_res.get("reasoning"):
                                _emit("thinking", {"delta": f"\n[模型归纳思考]\n{safe_truncate(llm_res['reasoning'], 1200)}\n"})
                            answer_md = llm_res["content"].strip()
                        else:
                            answer_md = (
                                f"已按固定模板 **「{tpl.name}」** 完成真实分层评测（最终状态：**{(final_task_out or {}).get('status', '已完成')}**）。\n\n"
                                f"{safe_truncate(report_md, 2400)}"
                            )
                else:
                    # ---- PATH B: Typed Autonomous Agent Loop (with Completion Verifier + HITL Queue) ----
                    _emit(
                        "thinking",
                        {"delta": f"[Agent 循环] 使用模型 {primary_ep.name} 启动强类型工具决策循环...\n"},
                    )
                    loop_res = await run_autonomous_agent_loop(
                        user_prompt=body.message.strip() or "请结合上传文档和当前仓库改动执行评测。",
                        history_messages=history_msgs,
                        deps=deps,
                    )
                    if loop_res.get("model_thoughts"):
                        _emit("thinking", {"delta": f"\n[模型推理]\n{safe_truncate(loop_res['model_thoughts'], 1500)}\n"})
                    answer_md = loop_res["answer"]
                    if loop_res.get("task_out"):
                        final_task_out = loop_res["task_out"]

                # Stream Markdown answer smoothly in chunks for responsive UX
                chunk_size = 64
                for idx in range(0, len(answer_md), chunk_size):
                    _emit("content_delta", {"delta": answer_md[idx : idx + chunk_size]})
                    await asyncio.sleep(0.01)

                elapsed_sec = round(time.perf_counter() - t0, 1)
                report_card = _build_report_card(final_task_out)
                final_agent_msg: dict[str, Any] = {
                    "id": agent_msg_id,
                    "role": "agent",
                    "content": answer_md,
                    "isStreaming": False,
                    "thinking": "".join(thinking_chunks).strip() or None,
                    "thinkingDuration": f"{elapsed_sec}s",
                    "thinkingExpanded": False,
                    "pixelStates": latest_pixels or None,
                    "stages": latest_stages or None,
                    "reportCard": report_card,
                }
                _persist_conversation_messages(
                    session_factory,
                    body.conversationId,
                    user_msg=user_msg_dict,
                    assistant_msg=final_agent_msg,
                    new_title=auto_title,
                )
                hitl_manager.finish_session(run_id, "completed")
                _emit(
                    "done",
                    {
                        "runId": run_id,
                        "userMessage": user_msg_dict,
                        "assistantMessage": final_agent_msg,
                        "task": final_task_out,
                        "conversationTitle": auto_title,
                        "routeMode": intent.route_mode,
                        "queue": run_session.queue_snapshot(),
                    },
                )
            except asyncio.CancelledError:
                elapsed_sec = round(time.perf_counter() - t0, 1)
                cancel_msg: dict[str, Any] = {
                    "id": agent_msg_id,
                    "role": "agent",
                    "content": "> ⏹️ 本次 Agent 执行已由人工中止。",
                    "isStreaming": False,
                    "thinking": "".join(thinking_chunks).strip() or None,
                    "thinkingDuration": f"{elapsed_sec}s",
                    "thinkingExpanded": False,
                    "pixelStates": latest_pixels or None,
                    "stages": latest_stages or None,
                    "reportCard": _build_report_card(final_task_out),
                }
                _persist_conversation_messages(
                    session_factory,
                    body.conversationId,
                    user_msg=user_msg_dict,
                    assistant_msg=cancel_msg,
                    new_title=auto_title,
                )
                hitl_manager.finish_session(run_id, "cancelled")
                _emit("cancelled", {"runId": run_id, "assistantMessage": cancel_msg})
            except Exception as exc:
                err_text = f"Agent 执行失败：{exc}"
                elapsed_sec = round(time.perf_counter() - t0, 1)
                err_msg: dict[str, Any] = {
                    "id": agent_msg_id,
                    "role": "agent",
                    "content": f"> ⚠️ {err_text}",
                    "isStreaming": False,
                    "thinking": "".join(thinking_chunks).strip() or None,
                    "thinkingDuration": f"{elapsed_sec}s",
                    "thinkingExpanded": False,
                    "pixelStates": latest_pixels or None,
                    "stages": latest_stages or None,
                    "reportCard": _build_report_card(final_task_out),
                }
                _persist_conversation_messages(
                    session_factory,
                    body.conversationId,
                    user_msg=user_msg_dict,
                    assistant_msg=err_msg,
                    new_title=auto_title,
                )
                hitl_manager.finish_session(run_id, "failed")
                _emit("error", {"runId": run_id, "error": err_text, "assistantMessage": err_msg})
            finally:
                out_queue.put_nowait(None)

        worker_task = asyncio.create_task(_worker())
        try:
            yield _sse_frame(
                "init",
                {
                    "runId": run_id,
                    "requireApproval": body.requireApproval,
                    "userMessage": user_msg_dict,
                    "agentMessageId": agent_msg_id,
                    "routeMode": intent.route_mode,
                    "conversationTitle": auto_title,
                },
            )
            while True:
                item = await out_queue.get()
                if item is None:
                    break
                ev, data = item
                yield _sse_frame(ev, data)
        finally:
            if not worker_task.done():
                hitl_manager.cancel_run(run_id)
                worker_task.cancel()
            elif run_session.status in {"running", "waiting_approval"}:
                hitl_manager.finish_session(run_id, "completed")

    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/runs/{run_id}")
def get_agent_run_status(run_id: str):
    """Inspect active or recently completed Agent HITL session state."""
    sess = hitl_manager.get_session(run_id)
    if not sess:
        raise HTTPException(status_code=404, detail="未找到对应的 Agent 运行会话")
    return sess.to_dict()


@router.post("/runs/{run_id}/queue")
def enqueue_agent_steering_message(run_id: str, body: SteeringEnqueueIn):
    """Enqueue a mid-run human steering message into the active Agent session."""
    try:
        item = hitl_manager.enqueue_message(run_id, body.message)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    sess = hitl_manager.get_session(run_id)
    return {"item": item.to_dict(), "queue": sess.queue_snapshot() if sess else []}


@router.delete("/runs/{run_id}/queue/{item_id}")
def withdraw_agent_steering_message(run_id: str, item_id: str):
    """Withdraw a queued human message before the Agent consumes it."""
    try:
        removed = hitl_manager.withdraw_message(run_id, item_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=400, detail="该消息不存在或已被 Agent 注入消费")
    sess = hitl_manager.get_session(run_id)
    return {"ok": True, "queue": sess.queue_snapshot() if sess else []}


@router.post("/runs/{run_id}/approval")
def resolve_agent_approval(run_id: str, body: ApprovalDecisionIn):
    """Approve (optionally with edited layers) or reject a paused HITL approval gate."""
    cleaned_layers: list[list[str]] | None = None
    if body.editedLayers is not None:
        cleaned_layers = [[c.strip() for c in ly if c and c.strip()] for ly in body.editedLayers if ly]
        cleaned_layers = [ly for ly in cleaned_layers if ly]
        invalid = [c for ly in cleaned_layers for c in ly if get_capability(c) is None]
        if invalid:
            raise HTTPException(status_code=400, detail=f"包含未注册的能力 ID: {', '.join(sorted(set(invalid)))}")
    try:
        gate = hitl_manager.resolve_approval(
            run_id,
            approval_id=body.approvalId,
            decision=body.decision,
            note=body.note,
            edited_layers=cleaned_layers,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return gate.to_dict()


@router.post("/runs/{run_id}/cancel")
def cancel_agent_run(run_id: str):
    """Gracefully cancel an active Agent run, its pending approval, and any bridged pipeline."""
    ok = hitl_manager.cancel_run(run_id)
    if not ok:
        raise HTTPException(status_code=404, detail="未找到对应的 Agent 运行会话")
    return {"ok": True, "runId": run_id}
