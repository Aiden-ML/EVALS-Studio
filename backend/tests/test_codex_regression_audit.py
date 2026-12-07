"""Regression tests covering all 8 Codex red-team audit defects."""

import asyncio
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from git import Actor
from git import Repo as GitRepo
from sqlalchemy.orm import sessionmaker

from app.capabilities.base import CapabilityResult, ModelEndpoint
from app.core.hitl_manager import hitl_manager
from app.core.orchestrator import (
    create_orchestrated_task_record,
    run_orchestrated_task,
    task_bus,
)
from app.database import get_db
from app.engines.agent_loop_engine import EvalAgentDeps, execute_pipeline_with_live_bridge
from app.main import app
from app.models_db import TaskRecordDB
from app.routers.agent import _build_report_card


def _get_session_factory():
    override = app.dependency_overrides[get_db]
    gen = override()
    db = next(gen)
    bind = db.get_bind()
    try:
        next(gen)
    except StopIteration:
        pass
    return sessionmaker(autocommit=False, autoflush=False, bind=bind)


def test_bug1_all_skipped_pipeline_never_reports_pass(client: TestClient, sample_local_git_repo: Path):
    """A pipeline whose only check is SKIPPED must NOT finish as '已通过' / 'PASS 通过'."""
    created = client.post(
        "/api/repos",
        json={"name": "no-tests-repo", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()
    repo = created["repo"]

    # Ensure no test suite exists in the repo
    res = client.post(
        "/api/tasks/run",
        json={
            "name": "Single Skipped Regression",
            "repoId": repo["id"],
            "branch": repo["branches"][0],
            "commitSha": repo["commits"][0]["sha"],
            "layers": [["cap-regression"]],
            "failFast": False,
        },
    )
    assert res.status_code == 200
    task_id = res.json()["id"]

    deadline = time.time() + 15
    final_task = None
    while time.time() < deadline:
        t = client.get(f"/api/tasks/{task_id}").json()
        if t["status"] != "运行中":
            final_task = t
            break
        time.sleep(0.1)

    assert final_task is not None
    assert final_task["status"] == "异常"
    assert "**SKIPPED**" in final_task["reportMarkdown"]
    card = _build_report_card(final_task)
    assert card is not None
    assert "SKIPPED" in card["verdict"]
    assert "PASS" not in card["verdict"]


def test_bug2_regression_invalid_sha_fails_closed_no_workdir_fallback(
    client: TestClient,
    sample_local_git_repo: Path,
):
    """When checkout of a specified commit SHA fails, cap-regression must fail closed and NOT run in workdir."""
    tests_dir = sample_local_git_repo / "tests"
    tests_dir.mkdir(exist_ok=True)
    (tests_dir / "test_pass.py").write_text("def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8")
    g = GitRepo(sample_local_git_repo)
    author = Actor("Dev", "dev@example.com")
    g.index.add(["tests/test_pass.py"])
    g.index.commit("test: add passing pytest", author=author, committer=author)
    g.close()

    repo = client.post(
        "/api/repos",
        json={"name": "reg-failclosed", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    res = client.post(
        "/api/capabilities/cap-regression/run",
        json={"repoId": repo["id"], "commitSha": "deadbeef1234567890"},
    )
    assert res.status_code == 200
    r = res.json()["result"]
    assert r["status"] == "ERROR"
    assert r["metrics"]["executed"] is False
    assert r["metrics"]["worktree_isolated"] is False
    assert any("检出失败" in f["title"] for f in r["findings"])


def test_bug3_sca_honors_selected_commit_snapshot(client: TestClient, sample_local_git_repo: Path):
    """cap-sca must scan the exact commit snapshot selected, not always the live working directory."""
    g = GitRepo(sample_local_git_repo)
    author = Actor("Dev", "dev@example.com")

    (sample_local_git_repo / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
    g.index.add(["requirements.txt"])
    c1 = g.index.commit("deps: add 1 dependency", author=author, committer=author)

    (sample_local_git_repo / "requirements.txt").write_text(
        "requests==2.31.0\nflask==3.0.0\n", encoding="utf-8"
    )
    g.index.add(["requirements.txt"])
    c2 = g.index.commit("deps: add 2nd dependency", author=author, committer=author)
    g.close()

    repo = client.post(
        "/api/repos",
        json={"name": "sca-commits", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    r1 = client.post(
        "/api/capabilities/cap-sca/run",
        json={"repoId": repo["id"], "commitSha": c1.hexsha, "extraParams": {"sca": {"offline": True}}},
    ).json()["result"]
    assert r1["status"] == "PASS"
    assert r1["metrics"]["dependencies_count"] == 1

    r2 = client.post(
        "/api/capabilities/cap-sca/run",
        json={"repoId": repo["id"], "commitSha": c2.hexsha, "extraParams": {"sca": {"offline": True}}},
    ).json()["result"]
    assert r2["status"] == "PASS"
    assert r2["metrics"]["dependencies_count"] == 2

    # Invalid commit SHA must fail closed instead of scanning live working directory
    r_bad = client.post(
        "/api/capabilities/cap-sca/run",
        json={"repoId": repo["id"], "commitSha": "nonexistent9999", "extraParams": {"sca": {"offline": True}}},
    ).json()["result"]
    assert r_bad["status"] == "ERROR"


def test_bug4_and_bug5_agent_tool_arg_mismatch_and_permutation_invariance(client: TestClient):
    """
    Bug #4: Wrong argument value (order_id 2002 vs expected 1001) must fail (score 0.0 / BLOCK).
    Bug #5: 20 trajectories (10 good + 10 bad) must produce identical score & gate regardless of ordering.
    """
    good_tr = {
        "input": "查询订单 1001 状态",
        "actual_output": "已查询订单 1001",
        "tools_called": [{"name": "get_order", "args": {"order_id": 1001}}],
        "expected_tools": [{"name": "get_order", "args": {"order_id": 1001}}],
    }
    wrong_arg_tr = {
        "input": "查询订单 1001 状态",
        "actual_output": "已查询订单 2002",
        "tools_called": [{"name": "get_order", "args": {"order_id": 2002}}],
        "expected_tools": [{"name": "get_order", "args": {"order_id": 1001}}],
    }

    # Bug #4 single case
    res_bad = client.post(
        "/api/capabilities/cap-agent-tool/run",
        json={"extraParams": {"agent_trajectories": [wrong_arg_tr]}},
    ).json()["result"]
    assert res_bad["status"] == "BLOCK"
    assert res_bad["metrics"]["tool_accuracy"] == 0.0

    res_ok = client.post(
        "/api/capabilities/cap-agent-tool/run",
        json={"extraParams": {"agent_trajectories": [good_tr]}},
    ).json()["result"]
    assert res_ok["status"] == "PASS"
    assert res_ok["metrics"]["tool_accuracy"] == 1.0

    # Bug #5 permutation invariance across 20 traces (10 good + 10 bad vs 10 bad + 10 good)
    batch_good_first = [good_tr] * 10 + [wrong_arg_tr] * 10
    batch_bad_first = [wrong_arg_tr] * 10 + [good_tr] * 10

    r_gf = client.post(
        "/api/capabilities/cap-agent-tool/run",
        json={"extraParams": {"agent_trajectories": batch_good_first}},
    ).json()["result"]
    r_bf = client.post(
        "/api/capabilities/cap-agent-tool/run",
        json={"extraParams": {"agent_trajectories": batch_bad_first}},
    ).json()["result"]

    assert r_gf["status"] == "BLOCK"
    assert r_bf["status"] == "BLOCK"
    assert r_gf["metrics"]["tool_accuracy"] == 0.5
    assert r_bf["metrics"]["tool_accuracy"] == 0.5
    assert r_gf["metrics"]["sample_count"] == 20
    assert r_bf["metrics"]["sample_count"] == 20
    assert "20" in r_gf["summary"]
    assert "20" in r_bf["summary"]


@pytest.mark.asyncio
async def test_bug6_report_write_failure_recovers_and_resumes_cleanly(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """When report persistence fails, task must transition to '异常' (not stuck running) and support resume."""
    sf = _get_session_factory()

    async def _fast_pass(cid: str, ctx, timeout_sec: float = 120.0):
        return CapabilityResult(
            capability_id=cid,
            capability_name="快速检查",
            status="PASS",
            summary="核验通过",
            duration_ms=10,
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fast_pass)

    def _boom_persist(*_args, **_kwargs):
        raise PermissionError("Simulated read-only report directory")

    from app.core import reporter as reporter_mod

    real_persist = reporter_mod.persist_report_file
    monkeypatch.setattr("app.core.orchestrator.persist_report_file", _boom_persist)

    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="Report Write Fail Recovery",
            layers=[["cap-lint"]],
            fail_fast=False,
        )
        row.save_path = str(tmp_path / "reports")
        db.commit()
        task_id = row.id
    finally:
        db.close()

    out = await run_orchestrated_task(task_id, session_factory=sf)
    assert out is not None
    assert out["status"] == "异常"
    assert out["canResume"] is True
    assert out["progressPct"] < 100
    assert any("报告写入失败" in lg["text"] for lg in out["logs"])

    # Restore report writer and resume via REST API (must NOT return 400!)
    monkeypatch.setattr("app.core.orchestrator.persist_report_file", real_persist)
    res_resume = client.post(f"/api/tasks/{task_id}/resume")
    assert res_resume.status_code == 200

    deadline = time.time() + 10
    final_task = None
    while time.time() < deadline:
        t = client.get(f"/api/tasks/{task_id}").json()
        if t["status"] != "运行中":
            final_task = t
            break
        time.sleep(0.05)

    assert final_task is not None
    assert final_task["status"] == "已通过"
    assert final_task["progressPct"] == 100
    assert final_task["reportPath"] is not None
    assert Path(final_task["reportPath"]).exists()


@pytest.mark.asyncio
async def test_bug7_cancel_agent_task_from_task_center_stops_execution_permanently(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Stopping an Agent-launched task via Task Center must abort real execution and NEVER flip back to '已通过'."""
    sf = _get_session_factory()
    started_evt = asyncio.Event()
    finished_slow_body = False

    async def _slow_cap(cid: str, ctx, timeout_sec: float = 120.0):
        nonlocal finished_slow_body
        started_evt.set()
        await asyncio.sleep(5.0)
        finished_slow_body = True
        return CapabilityResult(
            capability_id=cid,
            capability_name="慢速测试",
            status="PASS",
            summary="不应执行到这里",
            duration_ms=5000,
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _slow_cap)

    emitted: list[tuple[str, dict]] = []
    session = hitl_manager.start_session(
        conversation_id="conv-cancel-sync",
        require_approval=False,
        emit=lambda ev, data: emitted.append((ev, data)),
    )
    deps = EvalAgentDeps(
        session_factory=sf,
        repo_id="repo-cancel",
        repo_name="demo",
        repo_type="Local Git",
        repo_address="",
        branch="main",
        commit_sha="HEAD",
        primary_model=ModelEndpoint(name="deepseek-chat", provider="deepseek"),
        candidate_models=[],
        run_id=session.run_id,
        emit=lambda ev, data: emitted.append((ev, data)),
    )

    bridge_task = asyncio.create_task(
        execute_pipeline_with_live_bridge(
            deps,
            layers=[["cap-regression"]],
            task_name="Agent Cancel Sync Task",
        )
    )

    await asyncio.wait_for(started_evt.wait(), timeout=3.0)
    # Locate active task id bound to this HITL session
    task_id = session.active_task_id
    assert task_id is not None
    assert task_bus.is_running(task_id) is True

    # Cancel from Task Center REST API
    cancel_resp = client.post(f"/api/tasks/{task_id}/cancel")
    assert cancel_resp.status_code == 200

    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(bridge_task, timeout=3.0)

    assert finished_slow_body is False
    # Verify DB record remains '异常' and was NOT overwritten back to '已通过'
    db = sf()
    try:
        row = db.get(TaskRecordDB, task_id)
        assert row is not None
        assert row.status == "异常"
    finally:
        db.close()
    hitl_manager.finish_session(session.run_id, "cancelled")
