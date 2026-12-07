"""Comprehensive regression tests covering all 22 defects (BUG-01..BUG-22) from the Codex release audit."""

import asyncio
import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from git import Actor
from git import Repo as GitRepo
from sqlalchemy.orm import sessionmaker

from app.capabilities.acceptance_caps import _detect_regression_command
from app.capabilities.base import CapabilityResult, EvalContext, ModelEndpoint
from app.capabilities.registry import execute_capability
from app.core.orchestrator import (
    _resolve_model,
    create_orchestrated_task_record,
    run_orchestrated_task,
)
from app.database import get_db
from app.engines.agent_loop_engine import EvalAgentDeps, _create_eval_agent
from app.engines.sca_engine import discover_project_dependencies
from app.main import app
from app.models_db import ConversationDB, ModelConfigDB
from app.routers.agent import _resolve_models
from app.services.sandbox_service import execute_declarative_suite, run_in_sandbox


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


def test_bug01_new_repo_inherits_global_report_dir(
    client: TestClient,
    sample_local_git_repo: Path,
    tmp_path: Path,
):
    """BUG-01: Binding a new repo with empty customReportDir must inherit the configured global report dir."""
    global_dir = tmp_path / "global_reports"
    r_set = client.patch("/api/settings", json={"defaultReportDir": str(global_dir)})
    assert r_set.status_code == 200

    created = client.post(
        "/api/repos",
        json={"name": "inherit-global", "type": "Local Git", "address": str(sample_local_git_repo)},
    )
    assert created.status_code == 200
    repo = created.json()["repo"]
    assert not repo.get("customReportDir")

    sf = _get_session_factory()
    db = sf()
    try:
        task_row = create_orchestrated_task_record(
            db,
            name="Global Dir Inheritance",
            layers=[["cap-lint"]],
            repo_id=repo["id"],
        )
        assert Path(task_row.save_path) == global_dir
    finally:
        db.close()


def test_bug02_archive_delete_cannot_delete_restored_chat(client: TestClient, sample_local_git_repo: Path):
    """BUG-02: Stale DELETE /api/archive/chats/{id} after restore must return 404 and keep the active chat."""
    repo = client.post(
        "/api/repos",
        json={"name": "archive-guard", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]
    conv = client.post("/api/conversations", json={"repoId": repo["id"], "title": "Important Chat"}).json()
    cid = conv["id"]

    assert client.post(f"/api/conversations/{cid}/archive").status_code == 200
    assert client.post(f"/api/archive/chats/{cid}/restore").status_code == 200

    # Stale delete from archived list must NOT delete the restored active chat
    del_resp = client.delete(f"/api/archive/chats/{cid}")
    assert del_resp.status_code == 404
    active_ids = [c["id"] for c in client.get("/api/bootstrap").json()["conversations"]]
    assert cid in active_ids


def test_bug03_node_repo_with_tests_dir_uses_npm_not_pytest(tmp_path: Path):
    """BUG-03: Pure Node.js repo with a tests/ folder containing JS tests must select npm-test, not pytest."""
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "js-app", "scripts": {"test": "node tests/app.test.js"}}),
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "app.test.js").write_text("console.log('ok');\n", encoding="utf-8")

    detected = _detect_regression_command(tmp_path)
    assert detected is not None
    _cmd, _cwd, framework = detected
    assert framework == "npm-test"


@pytest.mark.asyncio
async def test_bug04_sandbox_timeout_kills_child_process_tree(tmp_path: Path):
    """BUG-04: On local command timeout, descendant child processes must also be killed and never write marker."""
    marker = tmp_path / "child_survived.txt"
    child_code = (
        f"import time, pathlib; time.sleep(0.9); pathlib.Path({str(marker)!r}).write_text('LEAKED')"
    )
    parent_code = (
        f"import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child_code!r}]); "
        f"time.sleep(5)"
    )

    res = await run_in_sandbox(
        [sys.executable, "-c", parent_code],
        tmp_path,
        timeout_sec=0.35,
        prefer_docker=False,
    )
    assert res.ok is False
    assert res.exit_code == -1
    await asyncio.sleep(1.3)
    assert not marker.exists(), "Child process survived parent sandbox timeout!"


def test_bug05_sca_multi_project_lockfiles_preserve_all_pinned_versions(tmp_path: Path):
    """BUG-05: Multi-subproject lockfiles locking 1.0.0 and 2.0.0 of same pkg must keep BOTH pinned versions."""
    app_a = tmp_path / "app-a"
    app_b = tmp_path / "app-b"
    app_a.mkdir()
    app_b.mkdir()

    # app-a has package.json range ^1.0.0 + lockfile pinning 1.0.0
    (app_a / "package.json").write_text(
        json.dumps({"name": "a", "dependencies": {"shared-lib": "^1.0.0"}}),
        encoding="utf-8",
    )
    (app_a / "package-lock.json").write_text(
        json.dumps({"packages": {"node_modules/shared-lib": {"version": "1.0.0"}}}),
        encoding="utf-8",
    )
    # app-b has lockfile pinning 2.0.0
    (app_b / "package-lock.json").write_text(
        json.dumps({"packages": {"node_modules/shared-lib": {"version": "2.0.0"}}}),
        encoding="utf-8",
    )

    scan = discover_project_dependencies(tmp_path)
    versions = {d["version"] for d in scan["dependencies"] if d["name"] == "shared-lib"}
    assert versions == {"1.0.0", "2.0.0"}


@pytest.mark.asyncio
async def test_bug06_declarative_suite_enforces_assertions_expect_error_http_url_and_empty_suite(client: TestClient):
    """BUG-06 (P0): Suite runner must enforce YAML assertions, expect_error failures, missing HTTP hosts, and 0-case suites."""
    # 1. Built-in example YAML passes, tampered assertion fails
    example_yaml = Path(__file__).resolve().parents[2] / "examples" / "integration-suite.yaml"
    suite_ok = yaml.safe_load(example_yaml.read_text(encoding="utf-8"))
    res_ok = await execute_declarative_suite(suite_ok)
    assert res_ok["passed"] == 1 and res_ok["failed"] == 0

    suite_bad = yaml.safe_load(example_yaml.read_text(encoding="utf-8"))
    suite_bad["testcases"][0]["steps"][0]["assertions"] = ["row_count == 1", "first_value == 999"]
    res_bad = await execute_declarative_suite(suite_bad)
    assert res_bad["failed"] == 1 and res_bad["passed"] == 0

    # 2. HTTP relative URL with no base_url must FAIL, not silently skip & pass
    res_no_host = await execute_declarative_suite(
        {"name": "no-host", "testcases": [{"name": "http", "steps": [{"type": "http", "url": "/health"}]}]}
    )
    assert res_no_host["failed"] == 1

    # 3. SQL with expect_error=True that unexpectedly succeeds must FAIL
    res_no_err = await execute_declarative_suite(
        {
            "name": "expect-err",
            "testcases": [
                {"name": "sql", "steps": [{"type": "sql", "query": "SELECT 1;", "expect_error": True}]}
            ],
        }
    )
    assert res_no_err["failed"] == 1

    # 4. Explicit 0-case suite via cap-sql (`suite` key) must BLOCK (never PASS)
    r_empty = client.post(
        "/api/capabilities/cap-sql/run",
        json={"extraParams": {"suite": {"name": "empty", "testcases": []}}},
    ).json()["result"]
    assert r_empty["status"] == "BLOCK"


def test_bug07_perf_engine_counts_401_and_404_as_errors(client: TestClient):
    """BUG-07: cap-perf must treat HTTP 401 and 404 responses as errors, not 0% error rate PASS."""

    class _StatusHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            code = 401 if self.path == "/unauth" else 404
            self.send_response(code)
            self.end_headers()
            self.wfile.write(b"err")

        def log_message(self, format, *args):  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), _StatusHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        for path in ("/unauth", "/missing"):
            r = client.post(
                "/api/capabilities/cap-perf/run",
                json={
                    "extraParams": {
                        "perf": {
                            "url": f"http://127.0.0.1:{port}{path}",
                            "concurrency": 2,
                            "total_requests": 4,
                            "max_error_rate_pct": 0.0,
                        }
                    }
                },
            ).json()["result"]
            assert r["status"] == "BLOCK"
            assert r["metrics"]["error_rate_pct"] == 100.0
    finally:
        server.shutdown()
        server.server_close()


def test_bug08_concurrency_probe_connection_failures_block(client: TestClient):
    """BUG-08: Unreachable target where all burst connections fail must BLOCK and report connection_errors."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    closed_port = sock.getsockname()[1]
    sock.close()

    r = client.post(
        "/api/capabilities/cap-concurrency/run",
        json={
            "extraParams": {
                "concurrency_target": {
                    "url": f"http://127.0.0.1:{closed_port}/buy",
                    "method": "POST",
                    "workers": 2,
                    "expect_max_success": 1,
                }
            }
        },
    ).json()["result"]
    assert r["status"] == "BLOCK"
    assert r["metrics"]["connection_errors"] == 2
    assert any("网络连接失败" in f["title"] for f in r["findings"])


def test_bug09_sca_osv_503_cannot_pass_as_zero_cve(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """BUG-09: When online OSV query fails with 503, cap-sca must WARN (never PASS with 0 CVE)."""
    (sample_local_git_repo / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")

    async def _osv_503(*_args, **_kwargs):
        return {"online": False, "queried": 1, "vulnerabilities": [], "error": "OSV API 返回 HTTP 503"}

    monkeypatch.setattr("app.capabilities.review_caps.query_osv_vulnerabilities", _osv_503)
    repo = client.post(
        "/api/repos",
        json={"name": "sca-503", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    r = client.post("/api/capabilities/cap-sca/run", json={"repoId": repo["id"]}).json()["result"]
    assert r["status"] == "WARN"
    assert any("漏洞库查询失败" in f["title"] for f in r["findings"])


def test_bug10_security_audit_without_repo_or_diff_returns_skipped(client: TestClient):
    """BUG-10: cap-sec with neither local repo nor diff must return SKIPPED, never PASS."""
    r = client.post("/api/capabilities/cap-sec/run", json={}).json()["result"]
    assert r["status"] == "SKIPPED"
    assert r["metrics"]["executed"] is False


def test_bug11_empty_judge_json_fails_acceptance_and_equivalence(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """BUG-11: Empty judge JSON `{}` must return ERROR (not 100% PASS) for cap-acceptance and cap-eq."""

    async def _empty_json(**kwargs):
        return {
            "ok": True,
            "content": "{}",
            "reasoning": "",
            "latencyMs": 5,
            "usage": {},
            "model": kwargs["model_name"],
            "error": None,
        }

    monkeypatch.setattr("app.capabilities.acceptance_caps.chat_completion", _empty_json)
    monkeypatch.setattr("app.capabilities.blackbox_caps.chat_completion", _empty_json)

    r_ac = client.post(
        "/api/capabilities/cap-acceptance/run",
        json={"requirementsText": "AC-1: 用户余额不可为负", "diffText": "+x = 1"},
    ).json()["result"]
    assert r_ac["status"] == "ERROR"
    assert r_ac["metrics"]["coverage_pct"] == 0.0

    r_eq = client.post(
        "/api/capabilities/cap-eq/run",
        json={"diffText": "+def pay(amount): return amount"},
    ).json()["result"]
    assert r_eq["status"] == "ERROR"


@pytest.mark.asyncio
async def test_bug12_partial_rag_judge_timeout_cannot_report_pass_1_0(monkeypatch: pytest.MonkeyPatch):
    """BUG-12: If 1 of 2 RAG samples times out, capability must surface the error and NOT return PASS."""

    async def _partial_eval(*_args, **_kwargs):
        return {
            "ok": True,
            "score": 1.0,
            "sample_count": 2,
            "evaluated_count": 1,
            "failed_count": 1,
            "reasons": ["[FaithfulnessMetric] OK"],
            "errors": ["FaithfulnessMetric: TimeoutError"],
        }

    monkeypatch.setattr("app.capabilities.ai_eval_caps.evaluate_rag_samples", _partial_eval)
    ctx = EvalContext(
        run_id="t-bug12",
        repo_id="r",
        repo_name="demo",
        repo_type="Local Git",
        repo_address="",
        branch="main",
        commit_sha="",
        primary_model=ModelEndpoint(name="m1", provider="deepseek"),
        extra_params={
            "use_metric_engine": True,
            "rag_samples": [
                {"question": "q1", "actual_output": "a1", "retrieval_context": ["a1"]},
                {"question": "q2", "actual_output": "a2", "retrieval_context": ["a2"]},
            ],
        },
    )
    res = await execute_capability("cap-rag-faith", ctx)
    assert res.status == "WARN"
    assert res.metrics["failed_count"] == 1
    assert any("失败/超时" in f.title for f in res.findings)


@pytest.mark.asyncio
async def test_bug13_ai_judge_high_score_with_p0_blocks_capability_and_pipeline(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """BUG-13 (P0): High score (1.0) + P0 finding from AI judge must BLOCK both capability and pipeline."""

    async def _p0_high_score(**kwargs):
        payload = {
            "score": 1.0,
            "summary": "发现严重提示词注入漏洞",
            "findings": [{"severity": "P0", "title": "系统提示词泄露", "description": "越权泄露"}],
        }
        return {
            "ok": True,
            "content": json.dumps(payload, ensure_ascii=False),
            "reasoning": "",
            "latencyMs": 10,
            "usage": {},
            "model": kwargs["model_name"],
            "error": None,
        }

    monkeypatch.setattr("app.capabilities.ai_eval_caps.chat_completion", _p0_high_score)
    r = client.post(
        "/api/capabilities/cap-rag-faith/run",
        json={"diffText": "+prompt='x'", "evalMode": "同步评测"},
    ).json()["result"]
    assert r["status"] == "BLOCK"

    sf = _get_session_factory()
    db = sf()
    try:
        row = create_orchestrated_task_record(db, name="AI P0 Gate", layers=[["cap-rag-faith"]], eval_mode="同步评测")
        task_id = row.id
    finally:
        db.close()

    out = await run_orchestrated_task(task_id, session_factory=sf)
    assert out is not None
    assert out["status"] == "异常"
    assert "**BLOCK**" in out["reportMarkdown"]


def test_bug14_dual_review_rejects_same_file_fake_consensus_and_single_side_failure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """BUG-14: Different bugs on same file must NOT form fake 100% consensus; 1-side failure must WARN, not PASS."""
    # Scenario A: two reviewers report completely different defects on app.py
    calls = {"n": 0}

    async def _diff_bugs(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            payload = {
                "summary": "A",
                "findings": [{"severity": "P0", "file_path": "app.py", "title": "SQL 注入风险", "description": "拼接 SQL"}],
            }
        else:
            payload = {
                "summary": "B",
                "findings": [{"severity": "P2", "file_path": "app.py", "title": "未使用的日志导入", "description": "import logging"}],
            }
        return {"ok": True, "content": json.dumps(payload, ensure_ascii=False), "reasoning": "", "latencyMs": 5, "usage": {}, "model": kwargs["model_name"], "error": None}

    monkeypatch.setattr("app.capabilities.review_caps.chat_completion", _diff_bugs)
    r_a = client.post("/api/capabilities/cap-dual/run", json={"diffText": "+x=1"}).json()["result"]
    assert r_a["status"] == "WARN"
    assert r_a["metrics"]["consensus_count"] == 0
    assert r_a["metrics"]["consensus_rate"] == 0.0

    # Scenario B: one reviewer fails, other returns 0 findings -> must WARN (NOT 100% PASS)
    calls["n"] = 0

    async def _one_fails(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"ok": False, "content": "", "reasoning": "", "latencyMs": 5, "usage": {}, "model": kwargs["model_name"], "error": "HTTP 502"}
        return {"ok": True, "content": json.dumps({"summary": "clean", "findings": []}), "reasoning": "", "latencyMs": 5, "usage": {}, "model": kwargs["model_name"], "error": None}

    monkeypatch.setattr("app.capabilities.review_caps.chat_completion", _one_fails)
    r_b = client.post("/api/capabilities/cap-dual/run", json={"diffText": "+x=1"}).json()["result"]
    assert r_b["status"] == "WARN"
    assert r_b["metrics"]["consensus_rate"] == 0.0
    assert any("单侧" in f["description"] or "调用失败" in f["title"] for f in r_b["findings"])


def test_bug15_branch_selection_resolves_requested_branch_tip_not_feature_sha(
    client: TestClient,
    sample_local_git_repo: Path,
):
    """BUG-15 (P0): Creating a task for branch `main` while `feature` is checked out must resolve main's tip SHA."""
    g = GitRepo(sample_local_git_repo)
    author = Actor("Dev", "dev@example.com")
    main_branch = g.active_branch.name
    main_sha = g.head.commit.hexsha[:7]

    g.git.checkout("-b", "feature")
    (sample_local_git_repo / "feat.txt").write_text("feature change\n", encoding="utf-8")
    g.index.add(["feat.txt"])
    feat_sha = g.index.commit("feat: branch commit", author=author, committer=author).hexsha[:7]
    g.close()
    assert main_sha != feat_sha

    repo = client.post(
        "/api/repos",
        json={"name": "multi-branch", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    sf = _get_session_factory()
    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="Main Branch Task",
            layers=[["cap-lint"]],
            repo_id=repo["id"],
            branch=main_branch,
            commit_sha="",
        )
        assert row.branch == main_branch
        assert row.commit_sha == main_sha
    finally:
        db.close()


@pytest.mark.asyncio
async def test_bug16_skipped_single_report_and_mixed_pipeline_never_pass(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """BUG-16 (P0): Single SKIPPED capability report must say SKIPPED, and mixed PASS+SKIPPED pipeline must WARN."""
    repo = client.post(
        "/api/repos",
        json={"name": "skip-mix", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    # 1. Single SKIPPED capability with persistReport=True must NOT say PASS 通过
    r_single = client.post(
        "/api/capabilities/cap-regression/run",
        json={"repoId": repo["id"], "commitSha": repo["commits"][0]["sha"], "persistReport": True},
    ).json()
    assert r_single["result"]["status"] == "SKIPPED"
    assert "SKIPPED" in (r_single["reportMarkdown"] or "")
    assert "PASS 通过" not in (r_single["reportMarkdown"] or "")

    # 2. Mixed pipeline: cap-regression (SKIPPED) + cap-lint (PASS) -> gate WARN (NOT PASS)
    async def _mixed(cid: str, ctx, timeout_sec: float = 120.0):
        if cid == "cap-regression":
            return CapabilityResult(capability_id=cid, capability_name="回归", status="SKIPPED", summary="无测试套件")
        return CapabilityResult(capability_id=cid, capability_name="规范", status="PASS", summary="通过")

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _mixed)
    sf = _get_session_factory()
    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="Mixed Skip Pipeline",
            layers=[["cap-regression", "cap-lint"]],
            repo_id=repo["id"],
            fail_fast=False,
        )
        tid = row.id
    finally:
        db.close()

    out = await run_orchestrated_task(tid, session_factory=sf)
    assert out is not None
    assert "**WARN**" in out["reportMarkdown"]
    assert "**PASS**" not in out["reportMarkdown"]


@pytest.mark.asyncio
async def test_bug17_report_only_resume_does_not_rerun_failfast_skipped_layer(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """BUG-17: Resuming after report write failure on a Fail-Fast task must NOT execute the skipped Stage 2."""
    executed_caps: list[str] = []

    async def _exec(cid: str, ctx, timeout_sec: float = 120.0):
        executed_caps.append(cid)
        if cid == "cap-lint":
            return CapabilityResult(capability_id=cid, capability_name="L1", status="BLOCK", summary="拦截")
        return CapabilityResult(capability_id=cid, capability_name="L2", status="PASS", summary="不应执行")

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _exec)
    from app.core import reporter as reporter_mod

    real_persist = reporter_mod.persist_report_file

    def _boom(*_args, **_kwargs):
        raise PermissionError("Report dir locked")

    monkeypatch.setattr("app.core.orchestrator.persist_report_file", _boom)

    sf = _get_session_factory()
    db = sf()
    try:
        row = create_orchestrated_task_record(
            db,
            name="FailFast Report Resume",
            layers=[["cap-lint"], ["cap-sec"]],
            fail_fast=True,
        )
        row.save_path = str(tmp_path / "reports")
        db.commit()
        tid = row.id
    finally:
        db.close()

    out1 = await run_orchestrated_task(tid, session_factory=sf)
    assert out1 is not None and out1["status"] == "异常" and out1["canResume"] is True
    assert executed_caps == ["cap-lint"]

    # Fix report writer and resume -> Stage 2 MUST NOT run and verdict must stay BLOCK (Fail-Fast)
    monkeypatch.setattr("app.core.orchestrator.persist_report_file", real_persist)
    out2 = await run_orchestrated_task(tid, session_factory=sf)
    assert out2 is not None
    assert executed_caps == ["cap-lint"]
    assert "BLOCK (Fail-Fast)" in out2["reportMarkdown"]
    assert out2["reportPath"] is not None


def test_bug18_duplicate_model_name_resolves_enabled_provider_only(client: TestClient):
    """BUG-18: When two providers share a model name and one is disabled, routing must resolve the enabled one."""
    sf = _get_session_factory()
    db = sf()
    try:
        db.add(
            ModelConfigDB(
                id="m-disabled-dup",
                name="shared-gpt",
                provider="openai",
                provider_label="Disabled Provider",
                enabled=False,
                base_url="http://127.0.0.1:19991/v1",
                api_key="bad-key",
                created_at=1,
            )
        )
        db.add(
            ModelConfigDB(
                id="m-enabled-dup",
                name="shared-gpt",
                provider="deepseek",
                provider_label="Enabled Provider",
                enabled=True,
                base_url="http://127.0.0.1:19992/v1",
                api_key="good-key",
                created_at=2,
            )
        )
        db.commit()

        ep_orch = _resolve_model(db, "shared-gpt")
        assert ep_orch.base_url == "http://127.0.0.1:19992/v1"
        assert ep_orch.api_key == "good-key"

        ep_agent, _cands = _resolve_models(db, "shared-gpt")
        assert ep_agent.base_url == "http://127.0.0.1:19992/v1"
        assert ep_agent.api_key == "good-key"
    finally:
        db.close()


@pytest.mark.asyncio
async def test_bug19_agent_read_repo_file_honors_pinned_commit_sha(
    client: TestClient,
    sample_local_git_repo: Path,
):
    """BUG-19: Agent `read_repo_file` tool must read from the pinned commit snapshot, not the live working tree."""
    g = GitRepo(sample_local_git_repo)
    author = Actor("Dev", "dev@example.com")
    main_branch = g.active_branch.name
    (sample_local_git_repo / "deps.txt").write_text("pkg-a==1.0\n", encoding="utf-8")
    g.index.add(["deps.txt"])
    g.index.commit("main: 1 dep", author=author, committer=author)

    g.git.checkout("-b", "feature-read")
    (sample_local_git_repo / "deps.txt").write_text("pkg-a==1.0\npkg-b==2.0\n", encoding="utf-8")
    g.index.add(["deps.txt"])
    feat_sha = g.index.commit("feat: 2 deps", author=author, committer=author).hexsha
    g.git.checkout(main_branch)  # Working tree is back on main (only 1 dep)!
    g.close()

    from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import FunctionModel

    seen_tool_content: list[str] = []

    def _model_fn(messages: list[ModelMessage], _info) -> ModelResponse:
        if len(messages) == 1:
            return ModelResponse(
                parts=[ToolCallPart(tool_name="read_repo_file", args={"relative_path": "deps.txt"})]
            )
        for msg in messages:
            for part in getattr(msg, "parts", []):
                content = getattr(part, "content", "")
                if isinstance(content, str) and "pkg-a" in content:
                    seen_tool_content.append(content)
        return ModelResponse(parts=[TextPart(content="读取完成")])

    deps = EvalAgentDeps(
        session_factory=_get_session_factory(),
        repo_id="r-read",
        repo_name="demo",
        repo_type="Local Git",
        repo_address=str(sample_local_git_repo),
        branch="feature-read",
        commit_sha=feat_sha,
        primary_model=ModelEndpoint(name="fn", provider="deepseek"),
        candidate_models=[],
        requires_evaluation=False,
    )
    agent = _create_eval_agent(FunctionModel(_model_fn), deps)
    await agent.run("读取 deps.txt", deps=deps)
    assert seen_tool_content, "read_repo_file output was not returned to model"
    assert "pkg-b==2.0" in seen_tool_content[-1]


def test_bug20_bootstrap_loads_skipped_warn_and_cancelled_report_cards_without_500(
    client: TestClient,
    sample_local_git_repo: Path,
):
    """BUG-20 (P0): Persisted SKIPPED/WARN/CANCELLED report cards must load cleanly in /api/bootstrap (200 OK)."""
    repo = client.post(
        "/api/repos",
        json={"name": "bootstrap-cards", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]
    conv = client.post("/api/conversations", json={"repoId": repo["id"], "title": "Verdict History"}).json()

    sf = _get_session_factory()
    db = sf()
    try:
        row = db.get(ConversationDB, conv["id"])
        assert row is not None
        msgs = [
            {
                "id": f"a-{idx}",
                "role": "agent",
                "content": f"Result {verdict}",
                "reportCard": {"title": "Report", "summary": "Summary", "verdict": verdict, "taskId": f"t-{idx}"},
            }
            for idx, verdict in enumerate(
                ["SKIPPED 未执行", "WARN 告警", "WARN 关注", "CANCELLED 已中止", "PASS 通过", "BLOCK 拦截"]
            )
        ]
        row.messages_json = json.dumps(msgs, ensure_ascii=False)
        db.commit()
    finally:
        db.close()

    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    found = [c for c in boot.json()["conversations"] if c["id"] == conv["id"]]
    assert len(found) == 1
    verdicts = [m["reportCard"]["verdict"] for m in found[0]["messages"]]
    assert "SKIPPED 未执行" in verdicts
    assert "CANCELLED 已中止" in verdicts
    assert "WARN 告警" in verdicts


def test_bug21_agent_chat_rejects_cross_repo_attachments(client: TestClient, sample_local_git_repo: Path):
    """BUG-21: Sending Repo A's attachmentId into Repo B's Agent conversation must return HTTP 400."""
    repo_a = client.post(
        "/api/repos",
        json={"name": "repo-a", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]
    repo_b = client.post(
        "/api/repos",
        json={"name": "repo-b", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]
    conv_b = client.post("/api/conversations", json={"repoId": repo_b["id"], "title": "Chat B"}).json()

    att_a = client.post(
        "/api/attachments",
        data={"repoId": repo_a["id"]},
        files={"file": ("prd.md", b"# PRD A\nAC-1", "text/markdown")},
    ).json()

    resp = client.post(
        "/api/agent/chat/stream",
        json={
            "conversationId": conv_b["id"],
            "repoId": repo_b["id"],
            "message": "按 PRD 验收",
            "attachmentIds": [att_a["id"]],
        },
    )
    assert resp.status_code == 400
    assert "跨仓库" in resp.json()["detail"]


def test_bug22_benchmark_cache_invalidates_on_seed_commit_or_config_change():
    """BUG-22: Benchmark runner must check `_cache_meta` (git_sha, seed, sample counts, models) before reusing cache."""
    bench_src = (Path(__file__).resolve().parents[2] / "benchmarks" / "run_benchmarks.py").read_text(encoding="utf-8")
    assert '"_cache_meta"' in bench_src
    assert 'cached.get("_cache_meta") == run_cache_meta' in bench_src
    assert "--no-cache" in bench_src


def test_agent_branch_main_runs_main_sha_not_feature_sha_and_matches_report(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """Agent invoked on `main` (via API branch or prompt) must execute `main`'s real SHA and match report SHA."""
    g = GitRepo(sample_local_git_repo)
    author = Actor("Dev", "dev@example.com")
    # Put a FAILING regression test on main, and a PASSING regression test on feature (checked out)
    g.git.checkout("main")
    (sample_local_git_repo / "tests").mkdir(exist_ok=True)
    (sample_local_git_repo / "tests" / "test_branch.py").write_text(
        "def test_main_fails():\n    assert False, 'main_commit_marker'\n",
        encoding="utf-8",
    )
    g.index.add(["tests/test_branch.py"])
    main_sha = g.index.commit("main: failing test", author=author, committer=author).hexsha[:7]

    g.git.checkout("-b", "feature-pass")
    (sample_local_git_repo / "tests" / "test_branch.py").write_text(
        "def test_feature_passes():\n    assert True\n",
        encoding="utf-8",
    )
    g.index.add(["tests/test_branch.py"])
    feat_sha = g.index.commit("feature: passing test", author=author, committer=author).hexsha[:7]
    g.close()
    assert main_sha != feat_sha

    repo = client.post(
        "/api/repos",
        json={"name": "agent-branch-check", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]
    conv = client.post("/api/conversations", json={"repoId": repo["id"], "title": "Branch Check"}).json()

    tpl_resp = client.put(
        "/api/templates/eval/etpl-branch-test",
        json={
            "id": "etpl-branch-test",
            "name": "分支回归模板",
            "tags": ["回归"],
            "desc": "单回归验证",
            "enabled": True,
            "hierarchyMode": "2级",
            "inheritChatModel": True,
            "primaryModel": "deepseek-chat",
            "candidateModels": ["deepseek-chat"],
            "evalMode": "同步评测",
            "layers": [["cap-regression"]],
            "boundReportTemplateId": "rtpl-2",
        },
    )
    assert tpl_resp.status_code == 200

    async def _fake_summary(**kwargs):
        return {
            "ok": True,
            "content": "汇总完成",
            "reasoning": "",
            "latencyMs": 5,
            "usage": {},
            "model": kwargs["model_name"],
            "error": None,
        }

    monkeypatch.setattr("app.routers.agent.chat_completion", _fake_summary)

    # Test BOTH: (1) API passes branch="main", and (2) browser sends default branch="feature-pass" while prompt names "main 分支"
    for req_branch, msg in (
        ("main", "@分支回归模板"),
        ("feature-pass", "在 main 分支上执行 @分支回归模板"),
    ):
        with client.stream(
            "POST",
            "/api/agent/chat/stream",
            json={
                "conversationId": conv["id"],
                "repoId": repo["id"],
                "branch": req_branch,
                "commitSha": "",
                "message": msg,
            },
        ) as resp:
            assert resp.status_code == 200
            raw_sse = "".join(resp.iter_text())

        done_payload = None
        for block in raw_sse.split("\n\n"):
            if block.startswith("event: done"):
                for line in block.splitlines():
                    if line.startswith("data: "):
                        done_payload = json.loads(line.removeprefix("data: "))
        assert done_payload is not None
        task_out = done_payload["task"]
        assert task_out["branch"] == "main"
        assert task_out["commitSha"] == main_sha
        assert task_out["commitSha"] != feat_sha
        # Must actually execute main's FAILING test (BLOCK / 异常), NOT feature-pass's PASS!
        assert task_out["status"] == "异常"
        assert task_out["gate"] == "BLOCK"
        assert main_sha in task_out["reportMarkdown"]
        assert feat_sha not in task_out["reportMarkdown"]


@pytest.mark.asyncio
async def test_mixed_lint_pass_and_regression_skipped_never_shows_pass_across_all_templates(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """Static PASS + Regression SKIPPED must NEVER report PASS across rtpl-1, rtpl-2 (版本全量验收报告), or custom templates."""
    from app.models_db import ReportTemplateDB
    from app.routers.agent import _build_report_card

    repo = client.post(
        "/api/repos",
        json={"name": "skip-tpl-invariance", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    async def _mixed_caps(cid: str, ctx, timeout_sec: float = 120.0):
        if cid == "cap-regression":
            return CapabilityResult(
                capability_id=cid,
                capability_name="存量测试沙箱回归",
                status="SKIPPED",
                summary="未在仓库中探测到标准存量测试套件。",
            )
        return CapabilityResult(
            capability_id=cid,
            capability_name="代码规范与死代码",
            status="PASS",
            summary="静态检查通过。",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _mixed_caps)

    sf = _get_session_factory()
    # Add a custom template intentionally omitting {{ block_status }}
    db = sf()
    try:
        db.add(
            ReportTemplateDB(
                id="rtpl-custom-no-gate",
                name="无门禁占位符自定义模板",
                tags_json="[]",
                enabled=True,
                markdown="# 自定义报告\n\n仓库：{{ repo_name }} · 提交：{{ commit_sha }}\n\n{{ sandbox_results }}",
                created_at=999999,
            )
        )
        db.commit()
    finally:
        db.close()

    for tpl_id in ("rtpl-2", "rtpl-1", "rtpl-custom-no-gate"):
        db = sf()
        try:
            row = create_orchestrated_task_record(
                db,
                name=f"Mixed Skip ({tpl_id})",
                layers=[["cap-lint", "cap-regression"]],
                repo_id=repo["id"],
                report_template_id=tpl_id,
                fail_fast=False,
            )
            tid = row.id
        finally:
            db.close()

        out = await run_orchestrated_task(tid, session_factory=sf)
        assert out is not None
        assert out["status"] == "异常", f"{tpl_id}: mixed skipped task must not be 已通过"
        assert out["gate"] == "WARN", f"{tpl_id}: gate must be WARN"
        assert out["skippedCapabilities"] == ["存量测试沙箱回归"]
        assert "**WARN**" in out["reportMarkdown"], f"{tpl_id}: report must record WARN gate"
        assert "**PASS**" not in out["reportMarkdown"]
        assert "存量测试沙箱回归" in out["reportMarkdown"]

        card = _build_report_card(out)
        assert card is not None
        assert card["verdict"] == "WARN 关注", f"{tpl_id}: report card must not show PASS"
        assert "未执行项：存量测试沙箱回归" in card["summary"]


@pytest.mark.asyncio
async def test_docker_sandbox_command_normalization_and_missing_runner_fail_closed(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """Docker sandbox must translate Windows host binaries to Linux container binaries and fail closed if image lacks pytest."""
    from app.services.sandbox_service import CommandExecResult, _normalize_docker_command

    assert _normalize_docker_command(
        [r"C:\Users\dev\.venv\Scripts\python.exe", "-m", "pytest", "-q"]
    ) == ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    assert _normalize_docker_command([r"C:\Program Files\nodejs\npm.CMD", "test"]) == ["npm", "test"]
    assert _normalize_docker_command(["go.exe", "test", "./..."]) == ["go", "test", "./..."]

    # Add a Python test file so cap-regression detects pytest
    (sample_local_git_repo / "tests").mkdir(exist_ok=True)
    (sample_local_git_repo / "tests" / "test_smoke.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    g = GitRepo(sample_local_git_repo)
    author = Actor("Dev", "dev@example.com")
    g.index.add(["tests/test_smoke.py"])
    sha = g.index.commit("test: add smoke", author=author, committer=author).hexsha[:7]
    g.close()

    repo = client.post(
        "/api/repos",
        json={"name": "docker-unit-check", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()["repo"]

    seen_calls: list[dict] = []

    async def _fake_docker_missing_pytest(command, workdir, **kwargs):
        seen_calls.append({"command": command, "image": kwargs.get("image"), "prefer_docker": kwargs.get("prefer_docker")})
        return CommandExecResult(
            ok=False,
            exit_code=1,
            stdout="",
            stderr="/usr/local/bin/python: No module named pytest",
            duration_ms=120,
            mode="docker",
        )

    monkeypatch.setattr("app.capabilities.acceptance_caps.run_in_sandbox", _fake_docker_missing_pytest)

    r = client.post(
        "/api/capabilities/cap-regression/run",
        json={
            "repoId": repo["id"],
            "commitSha": sha,
            "extraParams": {"prefer_docker": True, "docker_image": "python:3.12-slim"},
        },
    ).json()["result"]
    assert r["status"] == "ERROR"
    assert r["metrics"]["executed"] is False
    assert r["metrics"]["runner_mode"] == "docker"
    assert r["metrics"]["docker_image"] == "python:3.12-slim"
    assert seen_calls and seen_calls[0]["image"] == "python:3.12-slim" and seen_calls[0]["prefer_docker"] is True


