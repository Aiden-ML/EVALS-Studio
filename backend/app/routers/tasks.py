"""REST & Server-Sent Events (SSE) endpoints for orchestrated multi-layer evaluation tasks."""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from ..core.orchestrator import (
    create_orchestrated_task_record,
    launch_background_task,
    task_bus,
)
from ..database import get_db
from ..models_db import TaskRecordDB
from ..schemas import TaskRecordOut
from ..serializers import task_to_out

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskRunIn(BaseModel):
    name: str = ""
    layers: list[list[str]] = Field(default_factory=list)
    repoId: str | None = None
    branch: str = "main"
    commitSha: str = ""
    driver: Literal["Agent", "人工"] = "人工"
    primaryModel: str | None = None
    candidateModels: list[str] = Field(default_factory=list)
    evalMode: Literal["同步评测", "交叉评测"] = "交叉评测"
    reportTemplateId: str = "rtpl-1"
    failFast: bool = True
    requirementsText: str = ""
    attachmentIds: list[str] = Field(default_factory=list)
    extraParams: dict[str, Any] = Field(default_factory=dict)


def _make_session_factory(db: Session):
    """Derive a session factory bound to the active engine (production SQLite or isolated test DB)."""
    return sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind())


def _sse_frame(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get("", response_model=list[TaskRecordOut])
def list_tasks(
    repoId: str | None = Query(default=None),
    driver: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(TaskRecordDB)
    if repoId and repoId != "ALL":
        query = query.filter(TaskRecordDB.repo_id == repoId)
    if driver and driver != "ALL":
        query = query.filter(TaskRecordDB.driver == driver)
    if status and status != "ALL":
        query = query.filter(TaskRecordDB.status == status)
    rows = query.order_by(TaskRecordDB.created_at.desc()).all()
    return [task_to_out(r) for r in rows]


@router.get("/{task_id}", response_model=TaskRecordOut)
def get_task(task_id: str, db: Session = Depends(get_db)):
    row = db.get(TaskRecordDB, task_id)
    if not row:
        raise HTTPException(status_code=404, detail="任务记录不存在")
    return task_to_out(row)


@router.post("/run", response_model=TaskRecordOut)
async def start_task(body: TaskRunIn, db: Session = Depends(get_db)):
    try:
        row = create_orchestrated_task_record(
            db,
            name=body.name,
            layers=body.layers,
            repo_id=body.repoId,
            branch=body.branch,
            commit_sha=body.commitSha,
            driver=body.driver,
            primary_model=body.primaryModel,
            candidate_models=body.candidateModels,
            eval_mode=body.evalMode,
            report_template_id=body.reportTemplateId,
            fail_fast=body.failFast,
            requirements_text=body.requirementsText,
            attachment_ids=body.attachmentIds,
            extra_params=body.extraParams,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session_factory = _make_session_factory(db)
    launch_background_task(row.id, session_factory=session_factory)
    return task_to_out(row)


@router.get("/{task_id}/stream")
async def stream_task_events(task_id: str, db: Session = Depends(get_db)):
    row = db.get(TaskRecordDB, task_id)
    if not row:
        raise HTTPException(status_code=404, detail="任务记录不存在")

    initial_out = task_to_out(row).model_dump()
    session_factory = _make_session_factory(db)

    async def _event_gen() -> AsyncGenerator[str, None]:
        queue = task_bus.subscribe(task_id)
        try:
            # Always emit current persisted snapshot first so reconnects never miss state
            yield _sse_frame("snapshot", initial_out)
            if initial_out["status"] in {"已通过", "异常"} and not task_bus.is_running(task_id):
                yield _sse_frame(
                    "task_completed",
                    {
                        "taskId": task_id,
                        "status": initial_out["status"],
                        "reportPath": initial_out.get("reportPath"),
                    },
                )
                return

            while True:
                try:
                    packet = await asyncio.wait_for(queue.get(), timeout=15.0)
                    ev = str(packet.get("event") or "snapshot")
                    data = packet.get("data") or {}
                    yield _sse_frame(ev, data)
                    if ev == "task_completed":
                        return
                    if (
                        ev == "snapshot"
                        and data.get("status") in {"已通过", "异常"}
                        and queue.empty()
                        and not task_bus.is_running(task_id)
                    ):
                        return
                except TimeoutError:
                    # Check persisted DB state on heartbeat in case run already finished
                    check_db = session_factory()
                    try:
                        latest = check_db.get(TaskRecordDB, task_id)
                        if latest and latest.status in {"已通过", "异常"} and not task_bus.is_running(task_id):
                            latest_out = task_to_out(latest).model_dump()
                            yield _sse_frame("snapshot", latest_out)
                            yield _sse_frame("task_completed", {"taskId": task_id, "status": latest.status})
                            return
                    finally:
                        check_db.close()
                    yield ": keep-alive\n\n"
        finally:
            task_bus.unsubscribe(task_id, queue)

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{task_id}/cancel", response_model=TaskRecordOut)
async def cancel_task(task_id: str, db: Session = Depends(get_db)):
    row = db.get(TaskRecordDB, task_id)
    if not row:
        raise HTTPException(status_code=404, detail="任务记录不存在")

    signalled = task_bus.request_cancel(task_id)
    if not signalled and row.status == "运行中":
        row.status = "异常"
        db.commit()
        db.refresh(row)
        task_bus.publish(task_id, "snapshot", task_to_out(row).model_dump())
    return task_to_out(row)


@router.post("/{task_id}/resume", response_model=TaskRecordOut)
async def resume_task(task_id: str, db: Session = Depends(get_db)):
    row = db.get(TaskRecordDB, task_id)
    if not row:
        raise HTTPException(status_code=404, detail="任务记录不存在")
    if task_bus.is_running(task_id):
        return task_to_out(row)

    layers = json.loads(row.layers_json or "[]")
    checkpoint = json.loads(row.checkpoint_json or "{}")
    completed_idx = int(checkpoint.get("completed_layer_idx", -1))
    has_pending_layers = bool(layers) and completed_idx < len(layers) - 1
    has_pending_report = bool(checkpoint.get("report_pending"))
    if not (has_pending_layers or has_pending_report):
        raise HTTPException(status_code=400, detail="当前任务无可续跑的未完成阶段")

    row.status = "运行中"
    db.commit()
    db.refresh(row)

    session_factory = _make_session_factory(db)
    launch_background_task(row.id, session_factory=session_factory)
    return task_to_out(row)


@router.delete("/{task_id}")
def delete_task(task_id: str, db: Session = Depends(get_db)):
    row = db.get(TaskRecordDB, task_id)
    if not row:
        raise HTTPException(status_code=404, detail="任务记录不存在")
    if task_bus.is_running(task_id):
        task_bus.request_cancel(task_id)
    db.delete(row)
    db.commit()
    return {"ok": True, "deletedId": task_id}
