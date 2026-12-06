"""Comprehensive pytest suite for Step 3: native microkernel orchestrator, checkpoints, fail-fast, and SSE."""

import asyncio
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.capabilities.base import CapabilityResult, EvalContext, Finding
from app.core.orchestrator import (
    create_orchestrated_task_record,
    recover_orphaned_running_tasks,
    run_orchestrated_task,
)
from app.database import Base
from app.models_db import TaskRecordDB


@pytest.mark.asyncio
async def test_serial_layers_true_parallel_execution_and_finding_handoff(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    db_file = tmp_path / "orch.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    execution_order: list[str] = []
    received_prior_ids: list[str] = []

    async def _fake_exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        execution_order.append(f"start:{cap_id}")
        if cap_id in {"cap-lint", "cap-sca"}:
            await asyncio.sleep(0.18)
            execution_order.append(f"end:{cap_id}")
            return CapabilityResult(
                capability_id=cap_id,
                capability_name=cap_id,
                status="PASS",
                duration_ms=180,
                summary=f"{cap_id} ok",
                findings=[
                    Finding(
                        id=f"f-{cap_id}",
                        capability_id=cap_id,
                        severity="P2",
                        file_path="app.py:12",
                        title=f"Notice from {cap_id}",
                        description="minor style note",
                    )
                ],
                logs=[f"{cap_id} finished cleanly"],
            )
        # Downstream serial layer must receive prior_findings from Layer 1
        received_prior_ids.extend(f.id for f in ctx.prior_findings)
        execution_order.append(f"end:{cap_id}")
        return CapabilityResult(
            capability_id=cap_id,
            capability_name="Fact-Check",
            status="PASS",
            duration_ms=35,
            summary=f"Verified {len(ctx.prior_findings)} prior findings",
            logs=["Handoff confirmed"],
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fake_exec)

    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="双层并行+串行接力测试",
            layers=[["cap-lint", "cap-sca"], ["cap-fact"]],
            fail_fast=True,
        )
        task_id = row.id
    finally:
        db.close()

    t0 = time.perf_counter()
    final = await run_orchestrated_task(task_id, session_factory=sf)
    elapsed = time.perf_counter() - t0
    eng.dispose()

    assert final is not None
    assert final["status"] == "已通过"
    assert final["progressPct"] == 100
    assert final["reportPath"] and Path(final["reportPath"]).exists()
    assert "Notice from cap-lint" in final["reportMarkdown"]
    # Both Layer 1 capabilities ran concurrently (total < 0.34s vs 0.36s serial)
    assert elapsed < 0.34
    # Layer 2 started strictly AFTER Layer 1 finished and received both Layer 1 findings
    assert set(received_prior_ids) == {"f-cap-lint", "f-cap-sca"}
    assert execution_order.index("start:cap-fact") > execution_order.index("end:cap-lint")
    assert execution_order.index("start:cap-fact") > execution_order.index("end:cap-sca")


@pytest.mark.asyncio
async def test_fail_fast_circuit_breaker_and_checkpoint_resume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    db_file = tmp_path / "resume.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    calls: list[str] = []

    async def _blocking_exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        calls.append(cap_id)
        if cap_id == "cap-lint":
            return CapabilityResult(
                capability_id=cap_id,
                capability_name="代码规范",
                status="BLOCK",
                duration_ms=40,
                summary="检测到阻断项",
                findings=[
                    Finding(
                        id="blk-1",
                        capability_id=cap_id,
                        severity="P0",
                        title="Blocker secret leak",
                        description="hardcoded key",
                    )
                ],
            )
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="PASS",
            duration_ms=25,
            summary="Layer 2 passed",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _blocking_exec)

    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="熔断与断点续跑验证",
            layers=[["cap-lint"], ["cap-fact"]],
            fail_fast=True,
        )
        task_id = row.id
    finally:
        db.close()

    # Run 1: Layer 1 blocks -> Fail-Fast skips Layer 2 and leaves checkpoint resumable
    out1 = await run_orchestrated_task(task_id, session_factory=sf)
    assert out1 is not None
    assert out1["status"] == "异常"
    assert out1["canResume"] is True
    assert calls == ["cap-lint"]
    assert out1["stages"][1]["summaryText"] == "已熔断跳过"

    # Run 2: Resume from checkpoint -> skips already-completed Layer 1 and runs ONLY Layer 2
    calls.clear()
    out2 = await run_orchestrated_task(task_id, session_factory=sf)
    eng.dispose()
    assert out2 is not None
    assert calls == ["cap-fact"]
    assert out2["canResume"] is False
    assert out2["stages"][1]["status"] == "done"


def test_tasks_rest_api_sse_stream_and_delete(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    seen_diffs: list[str] = []

    async def _fast_exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        seen_diffs.append(ctx.diff_text)
        await asyncio.sleep(0.02)
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="PASS",
            duration_ms=20,
            summary=f"{cap_id} pass",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fast_exec)

    # Use persistent ASGI event loop context so background asyncio.create_task runs to completion like uvicorn
    with client:
        # Bind a real local Git repo so _build_eval_context exercises async get_commit_diff end-to-end
        repo_resp = client.post(
            "/api/repos",
            json={"name": "orch-real-repo", "type": "Local Git", "address": str(sample_local_git_repo)},
        )
        assert repo_resp.status_code == 200
        repo_id = repo_resp.json()["repo"]["id"]

        # Reject empty layers
        bad = client.post("/api/tasks/run", json={"name": "empty", "layers": []})
        assert bad.status_code == 400

        started = client.post(
            "/api/tasks/run",
            json={
                "name": "API SSE 端到端测试",
                "repoId": repo_id,
                "layers": [["cap-lint", "cap-sca"], ["cap-fact"]],
                "failFast": True,
            },
        )
        assert started.status_code == 200
        task_id = started.json()["id"]

        # Stream SSE until completion and verify 100% snapshot arrives BEFORE task_completed
        events_seen: list[str] = []
        last_snapshot_data: dict[str, object] = {}
        current_event = ""
        with client.stream("GET", f"/api/tasks/{task_id}/stream") as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]
            for line in resp.iter_lines():
                if line.startswith("event: "):
                    current_event = line.removeprefix("event: ").strip()
                    events_seen.append(current_event)
                elif line.startswith("data: ") and current_event == "snapshot":
                    import json

                    last_snapshot_data = json.loads(line.removeprefix("data: "))
                if current_event == "task_completed" and line == "":
                    break

        assert "snapshot" in events_seen
        assert "task_completed" in events_seen
        assert last_snapshot_data.get("progressPct") == 100
        assert bool(last_snapshot_data.get("reportMarkdown"))
        assert any("insufficient balance" in d for d in seen_diffs)

        detail = client.get(f"/api/tasks/{task_id}")
        assert detail.status_code == 200
        assert detail.json()["status"] == "已通过"
        assert detail.json()["progressPct"] == 100

        listed = client.get("/api/tasks", params={"status": "已通过"})
        assert listed.status_code == 200
        assert any(t["id"] == task_id for t in listed.json())

        deleted = client.delete(f"/api/tasks/{task_id}")
        assert deleted.status_code == 200
        assert client.get(f"/api/tasks/{task_id}").status_code == 404


def test_sqlite_migration_helper_adds_columns_idempotently(tmp_path: Path):
    from app.database import ensure_sqlite_migrations

    db_file = tmp_path / "mig.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    # Calling twice must stay idempotent without errors
    ensure_sqlite_migrations(eng)
    ensure_sqlite_migrations(eng)
    assert TaskRecordDB.__tablename__ == "tasks"
    eng.dispose()


def test_task_run_input_validation_boundaries(client: TestClient):
    # Unknown capability ID rejected with 400
    r1 = client.post("/api/tasks/run", json={"name": "bad-cap", "layers": [["cap-does-not-exist"]]})
    assert r1.status_code == 400
    assert "未注册" in r1.json()["detail"]

    # Exceeding max 12 layers rejected with 400
    r2 = client.post("/api/tasks/run", json={"name": "too-deep", "layers": [["cap-lint"] for _ in range(13)]})
    assert r2.status_code == 400
    assert "12" in r2.json()["detail"]

    # Exceeding max 36 capabilities rejected with 400
    r3 = client.post(
        "/api/tasks/run",
        json={"name": "too-wide", "layers": [["cap-lint"] * 10 for _ in range(4)]},
    )
    assert r3.status_code == 400
    assert "36" in r3.json()["detail"]


@pytest.mark.asyncio
async def test_fail_fast_disabled_runs_downstream_stage_despite_blocker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    db_file = tmp_path / "nofailfast.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    executed: list[str] = []

    async def _exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        executed.append(cap_id)
        if cap_id == "cap-lint":
            return CapabilityResult(
                capability_id=cap_id,
                capability_name="代码规范",
                status="BLOCK",
                duration_ms=20,
                summary="阻断项",
            )
        return CapabilityResult(
            capability_id=cap_id,
            capability_name="性能基线",
            status="PASS",
            duration_ms=25,
            summary="下游继续完成",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _exec)
    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="关闭熔断继续执行验证",
            layers=[["cap-lint"], ["cap-perf"]],
            fail_fast=False,
        )
        task_id = row.id
    finally:
        db.close()

    out = await run_orchestrated_task(task_id, session_factory=sf)
    eng.dispose()
    assert out is not None
    assert executed == ["cap-lint", "cap-perf"]
    assert out["stages"][1]["status"] == "done"
    assert out["canResume"] is False
    assert out["progressPct"] == 100


def test_rest_midflight_cancel_and_resume_to_completion(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    slow_first_run = {"enabled": True}

    async def _cancellable_exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        if slow_first_run["enabled"]:
            await asyncio.sleep(5.0)
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="PASS",
            duration_ms=15,
            summary=f"{cap_id} completed",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _cancellable_exec)

    with client:
        created = client.post(
            "/api/tasks/run",
            json={"name": "中途取消与断点续跑", "layers": [["cap-lint"], ["cap-perf"]], "failFast": True},
        )
        assert created.status_code == 200
        task_id = created.json()["id"]

        # Cancel actively running task mid-flight
        cancel_resp = client.post(f"/api/tasks/{task_id}/cancel")
        assert cancel_resp.status_code == 200

        # Wait briefly via SSE stream until cancellation terminal state is persisted
        with client.stream("GET", f"/api/tasks/{task_id}/stream") as resp:
            for line in resp.iter_lines():
                if line.startswith("event: task_completed"):
                    break

        after_cancel = client.get(f"/api/tasks/{task_id}").json()
        assert after_cancel["status"] == "异常"
        assert after_cancel["canResume"] is True

        # Switch mock to fast completion and resume via REST API
        slow_first_run["enabled"] = False
        resumed = client.post(f"/api/tasks/{task_id}/resume")
        assert resumed.status_code == 200

        with client.stream("GET", f"/api/tasks/{task_id}/stream") as resp:
            for line in resp.iter_lines():
                if line.startswith("event: task_completed"):
                    break

        final = client.get(f"/api/tasks/{task_id}").json()
        assert final["status"] == "已通过"
        assert final["progressPct"] == 100
        assert final["canResume"] is False

        # Resuming an already completed task must return 400
        bad_resume = client.post(f"/api/tasks/{task_id}/resume")
        assert bad_resume.status_code == 400


def test_task_api_404_boundaries(client: TestClient):
    missing = "task-nonexistent-999"
    assert client.get(f"/api/tasks/{missing}").status_code == 404
    assert client.get(f"/api/tasks/{missing}/stream").status_code == 404
    assert client.post(f"/api/tasks/{missing}/cancel").status_code == 404
    assert client.post(f"/api/tasks/{missing}/resume").status_code == 404
    assert client.delete(f"/api/tasks/{missing}").status_code == 404


def test_orphan_running_task_recovery_on_server_restart(tmp_path: Path):
    db_file = tmp_path / "orphan.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="重启中断孤儿任务",
            layers=[["cap-lint"], ["cap-perf"]],
        )
        task_id = row.id
        assert row.status == "运行中"

        recovered = recover_orphaned_running_tasks(db)
        assert recovered == 1

        refreshed = db.get(TaskRecordDB, task_id)
        assert refreshed is not None
        assert refreshed.status == "异常"
        assert "服务重启导致任务中断" in refreshed.logs_json
    finally:
        db.close()
        eng.dispose()
