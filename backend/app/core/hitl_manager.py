"""
Human-in-the-Loop (HITL) Steering Message Queue & Approval Gate Manager.

Provides per-run interactive control for active Agent sessions:
- Bounded FIFO steering queue allowing users to inject mid-run guidance or withdraw queued items.
- Asynchronous approval gates that pause before pipeline execution until the human approves, edits, or rejects.
- Coordinated graceful cancellation across both the Agent loop and any bridged Step 3 orchestrator task.
"""

import asyncio
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from .guardrails import redact_secrets
from .orchestrator import task_bus

MAX_STEERING_QUEUE_SIZE = 20
MAX_STEERING_MESSAGE_CHARS = 4000


@dataclass
class QueuedSteeringMessage:
    id: str
    content: str
    created_at: int
    status: Literal["queued", "consumed", "cancelled"] = "queued"
    consumed_at: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "createdAt": self.created_at,
            "status": self.status,
            "consumedAt": self.consumed_at,
        }


@dataclass
class PendingApprovalGate:
    id: str
    run_id: str
    action_type: str
    title: str
    summary: str
    payload: dict[str, Any]
    created_at: int
    status: Literal["pending", "approved", "rejected", "timeout", "cancelled"] = "pending"
    decision_note: str = ""
    edited_layers: list[list[str]] | None = None
    _event: asyncio.Event = field(default_factory=asyncio.Event, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "runId": self.run_id,
            "actionType": self.action_type,
            "title": self.title,
            "summary": self.summary,
            "payload": self.payload,
            "createdAt": self.created_at,
            "status": self.status,
            "decisionNote": self.decision_note,
            "editedLayers": self.edited_layers,
        }


@dataclass
class AgentRunSession:
    run_id: str
    conversation_id: str
    require_approval: bool = False
    status: Literal["running", "waiting_approval", "completed", "cancelled", "failed"] = "running"
    created_at: int = field(default_factory=lambda: int(time.time() * 1000))
    steering_queue: list[QueuedSteeringMessage] = field(default_factory=list)
    pending_approval: PendingApprovalGate | None = None
    active_task_id: str | None = None
    cancel_requested: bool = False
    emit: Callable[[str, dict[str, Any]], None] = field(default=lambda _ev, _data: None, repr=False)

    def queue_snapshot(self) -> list[dict[str, Any]]:
        return [item.to_dict() for item in self.steering_queue]

    def to_dict(self) -> dict[str, Any]:
        return {
            "runId": self.run_id,
            "conversationId": self.conversation_id,
            "requireApproval": self.require_approval,
            "status": self.status,
            "createdAt": self.created_at,
            "activeTaskId": self.active_task_id,
            "cancelRequested": self.cancel_requested,
            "queue": self.queue_snapshot(),
            "pendingApproval": self.pending_approval.to_dict() if self.pending_approval else None,
        }


class AgentHITLManager:
    """In-process registry coordinating active Agent runs, steering queues, and approval gates."""

    def __init__(self) -> None:
        self._sessions: dict[str, AgentRunSession] = {}

    def start_session(
        self,
        *,
        conversation_id: str,
        require_approval: bool = False,
        emit: Callable[[str, dict[str, Any]], None] | None = None,
        run_id: str | None = None,
    ) -> AgentRunSession:
        rid = run_id or f"run-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        session = AgentRunSession(
            run_id=rid,
            conversation_id=conversation_id,
            require_approval=require_approval,
            emit=emit or (lambda _ev, _data: None),
        )
        self._sessions[rid] = session
        return session

    def get_session(self, run_id: str) -> AgentRunSession | None:
        return self._sessions.get(run_id)

    def bind_active_task(self, run_id: str, task_id: str | None) -> None:
        sess = self._sessions.get(run_id)
        if sess:
            sess.active_task_id = task_id

    def enqueue_message(self, run_id: str, content: str) -> QueuedSteeringMessage:
        sess = self._sessions.get(run_id)
        if not sess:
            raise KeyError("未找到对应的运行中 Agent 会话")
        if sess.status not in {"running", "waiting_approval"}:
            raise ValueError("该 Agent 会话已结束，请直接发送新一轮对话")

        cleaned = redact_secrets((content or "").strip())
        if not cleaned:
            raise ValueError("插队指令内容不能为空")
        if len(cleaned) > MAX_STEERING_MESSAGE_CHARS:
            raise ValueError(f"单条插队指令不能超过 {MAX_STEERING_MESSAGE_CHARS} 字符")

        active_count = sum(1 for m in sess.steering_queue if m.status == "queued")
        if active_count >= MAX_STEERING_QUEUE_SIZE:
            raise ValueError(f"待注入队列已达上限（{MAX_STEERING_QUEUE_SIZE} 条），请等待 Agent 消费后再追加")

        item = QueuedSteeringMessage(
            id=f"q-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}",
            content=cleaned,
            created_at=int(time.time() * 1000),
        )
        sess.steering_queue.append(item)
        sess.emit("queue_updated", {"runId": run_id, "queue": sess.queue_snapshot()})
        return item

    def withdraw_message(self, run_id: str, item_id: str) -> bool:
        sess = self._sessions.get(run_id)
        if not sess:
            raise KeyError("未找到对应的运行中 Agent 会话")
        for item in sess.steering_queue:
            if item.id == item_id:
                if item.status != "queued":
                    return False
                item.status = "cancelled"
                sess.emit("queue_updated", {"runId": run_id, "queue": sess.queue_snapshot()})
                return True
        return False

    def drain_queued_messages(self, run_id: str) -> list[QueuedSteeringMessage]:
        """Atomically pop and mark all pending queued human messages as consumed."""
        sess = self._sessions.get(run_id)
        if not sess:
            return []
        now_ms = int(time.time() * 1000)
        consumed: list[QueuedSteeringMessage] = []
        for item in sess.steering_queue:
            if item.status == "queued":
                item.status = "consumed"
                item.consumed_at = now_ms
                consumed.append(item)
        if consumed:
            sess.emit(
                "queue_consumed",
                {
                    "runId": run_id,
                    "items": [c.to_dict() for c in consumed],
                    "queue": sess.queue_snapshot(),
                },
            )
            sess.emit("queue_updated", {"runId": run_id, "queue": sess.queue_snapshot()})
        return consumed

    def format_steering_injection(self, items: list[QueuedSteeringMessage]) -> str:
        if not items:
            return ""
        lines = [f"- {m.content}" for m in items]
        return (
            "\n\n【人工实时插队指令 (Steering Queue)】\n"
            + "\n".join(lines)
            + "\n请务必在接下来的决策、工具调用或最终结论中优先响应上述人工补充指令。"
        )

    async def request_approval(
        self,
        run_id: str,
        *,
        action_type: str = "run_eval_pipeline",
        title: str,
        summary: str,
        payload: dict[str, Any],
        timeout_sec: float = 300.0,
    ) -> PendingApprovalGate:
        sess = self._sessions.get(run_id)
        if not sess:
            raise KeyError("未找到对应的运行中 Agent 会话")

        gate = PendingApprovalGate(
            id=f"apr-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}",
            run_id=run_id,
            action_type=action_type,
            title=title,
            summary=summary,
            payload=payload,
            created_at=int(time.time() * 1000),
        )
        if sess.cancel_requested:
            gate.status = "cancelled"
            gate.decision_note = "会话已由人工中止"
            return gate

        sess.pending_approval = gate
        sess.status = "waiting_approval"
        sess.emit("approval_required", gate.to_dict())

        try:
            await asyncio.wait_for(gate._event.wait(), timeout=timeout_sec)
        except TimeoutError:
            gate.status = "timeout"
            gate.decision_note = f"超过 {int(timeout_sec)}s 未获人工审批，已自动驳回"
        finally:
            if sess.status == "waiting_approval":
                sess.status = "cancelled" if sess.cancel_requested else "running"
            sess.emit("approval_resolved", gate.to_dict())
            sess.pending_approval = None

        return gate

    def resolve_approval(
        self,
        run_id: str,
        *,
        approval_id: str,
        decision: Literal["approve", "reject"],
        note: str = "",
        edited_layers: list[list[str]] | None = None,
    ) -> PendingApprovalGate:
        sess = self._sessions.get(run_id)
        if not sess:
            raise KeyError("未找到对应的运行中 Agent 会话")
        gate = sess.pending_approval
        if not gate or gate.id != approval_id or gate.status != "pending":
            raise ValueError("当前没有待处理的匹配审批请求")

        gate.status = "approved" if decision == "approve" else "rejected"
        gate.decision_note = redact_secrets((note or "").strip())[:1000]
        if decision == "approve" and edited_layers:
            gate.edited_layers = edited_layers
        gate._event.set()
        return gate

    def cancel_run(self, run_id: str) -> bool:
        sess = self._sessions.get(run_id)
        if not sess:
            return False
        sess.cancel_requested = True
        sess.status = "cancelled"
        if sess.pending_approval and sess.pending_approval.status == "pending":
            sess.pending_approval.status = "cancelled"
            sess.pending_approval.decision_note = "人工中止了当前 Agent 会话"
            sess.pending_approval._event.set()
        if sess.active_task_id:
            task_bus.request_cancel(sess.active_task_id)
        sess.emit("thinking", {"delta": "\n[人工控制] 已收到中止信号，正在安全终止当前执行...\n"})
        return True

    def is_cancelled(self, run_id: str) -> bool:
        sess = self._sessions.get(run_id)
        return bool(sess and sess.cancel_requested)

    def finish_session(
        self,
        run_id: str,
        status: Literal["completed", "cancelled", "failed"] = "completed",
    ) -> None:
        sess = self._sessions.get(run_id)
        if not sess:
            return
        sess.status = status
        if sess.pending_approval and sess.pending_approval.status == "pending":
            sess.pending_approval.status = "cancelled"
            sess.pending_approval._event.set()
        # Keep only the most recent 64 finished sessions in memory to prevent unbounded growth
        finished_ids = [
            k
            for k, v in self._sessions.items()
            if v.status in {"completed", "cancelled", "failed"} and k != run_id
        ]
        if len(finished_ids) > 64:
            for stale_id in finished_ids[:-64]:
                self._sessions.pop(stale_id, None)


hitl_manager = AgentHITLManager()
