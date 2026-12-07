"""Comprehensive pytest suite for Step 2: 7 real industrial engines and 18 full-lifecycle capabilities."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.capabilities.base import ModelEndpoint
from app.core.guardrails import redact_secrets, run_with_timeout, scan_secret_leaks
from app.core.reporter import persist_report_file, render_report_markdown
from app.engines.ai_metrics_engine import evaluate_agent_trajectories
from app.engines.contract_fuzz_engine import discover_openapi_spec, validate_openapi_document
from app.engines.perf_engine import run_http_perf_baseline
from app.engines.sca_engine import discover_project_dependencies
from app.engines.static_engine import run_ast_lint_scan, run_security_static_audit
from app.engines.suite_runner_engine import get_runner_binary, run_yaml_integration_suite
from app.services.llm_service import extract_json_block
from app.services.sandbox_service import checkout_readonly_worktree, execute_declarative_suite


def test_list_18_full_lifecycle_capabilities(client: TestClient):
    res = client.get("/api/capabilities")
    assert res.status_code == 200
    caps = res.json()
    assert len(caps) == 18
    expected_ids = {
        "cap-dual",
        "cap-fact",
        "cap-lint",
        "cap-sec",
        "cap-sca",
        "cap-eq",
        "cap-bound",
        "cap-contract",
        "cap-sql",
        "cap-scenario",
        "cap-concurrency",
        "cap-perf",
        "cap-regression",
        "cap-acceptance",
        "cap-rag-ret",
        "cap-rag-faith",
        "cap-agent-tool",
        "cap-agent-task",
    }
    assert {c["id"] for c in caps} == expected_ids
    categories = {c["category"] for c in caps}
    assert len(categories) == 5

    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    assert len(boot.json()["capabilities"]) == 18


@pytest.mark.asyncio
async def test_real_static_engines_ast_lint_and_security_audit(tmp_path: Path):
    sample_dir = tmp_path / "vuln_pkg"
    sample_dir.mkdir()
    # Deliberately include unused import (AST lint) + eval/subprocess shell=True (security audit)
    (sample_dir / "bad_code.py").write_text(
        "import os\nimport json\n\n"
        "def run_user(cmd: str):\n"
        "    unused_val = 123\n"
        "    return eval(cmd)\n",
        encoding="utf-8",
    )

    lint = await run_ast_lint_scan(sample_dir)
    assert lint["ok"] is True
    assert lint["total"] >= 2

    sec = await run_security_static_audit(sample_dir)
    assert sec["ok"] is True
    assert sec["total"] >= 1
    assert any(i["test_id"] == "B307" for i in sec["issues"])


@pytest.mark.asyncio
async def test_real_binary_suite_runner_and_sql_assertions():
    # 1. Test real native binary runner if installed in backend/bin/
    binary = get_runner_binary()
    if binary is not None:
        native_suite = {
            "name": "native-smoke",
            "testcases": [
                {
                    "name": "exec-echo-assert",
                    "steps": [
                        {
                            "type": "exec",
                            "script": "echo EVALS_OK",
                            "assertions": ["result.code ShouldEqual 0", "result.systemout ShouldContainSubstring EVALS_OK"],
                        }
                    ],
                }
            ],
        }
        bin_res = await run_yaml_integration_suite(native_suite)
        assert bin_res["engine"] == "evals-runner-binary"
        assert bin_res["passed"] == 1
        assert bin_res["failed"] == 0

    # 2. Test declarative SQLite transactional assertions
    sql_suite = {
        "testcases": [
            {
                "name": "wallet-check-constraint",
                "steps": [
                    {"type": "sql", "query": "CREATE TABLE w (id INT, bal INT CHECK(bal >= 0)); INSERT INTO w VALUES (1, 100);"},
                    {"type": "sql", "query": "UPDATE w SET bal = bal - 150 WHERE id = 1;", "expect_error": True},
                    {"type": "sql", "query": "SELECT * FROM w WHERE id = 1 AND bal = 100;", "expect_row_count": 1},
                ],
            }
        ]
    }
    sql_res = await execute_declarative_suite(sql_suite)
    assert sql_res["passed"] == 1 and sql_res["failed"] == 0


@pytest.mark.asyncio
async def test_real_openapi_contract_discovery_and_validation(tmp_path: Path):
    spec_file = tmp_path / "openapi.json"
    spec_file.write_text(
        json.dumps({"openapi": "3.1.0", "info": {"title": "Demo", "version": "1.0"}, "paths": {"/health": {"get": {}}, "/orders": {"post": {}}}}),
        encoding="utf-8",
    )
    found = discover_openapi_spec(tmp_path)
    assert found == spec_file
    info = validate_openapi_document(spec_file)
    assert info["valid"] is True
    assert info["endpoints"] == 2


@pytest.mark.asyncio
async def test_real_industrial_agent_tool_correctness_metric():
    # ToolCorrectnessMetric runs deterministically on tool names/args without needing outbound LLM calls
    trajectories = [
        {
            "input": "Query order #1001",
            "actual_output": "Order #1001 is PAID.",
            "tools_called": [{"name": "get_order", "args": {"order_id": "1001"}}],
            "expected_tools": [{"name": "get_order", "args": {"order_id": "1001"}}],
        }
    ]
    res = await evaluate_agent_trajectories(trajectories, ModelEndpoint(name="deepseek-flash"), "tool", threshold=0.85)
    assert res["ok"] is True
    assert res["score"] == 1.0


@pytest.mark.asyncio
async def test_real_regression_capability_runs_pytest_in_worktree(client: TestClient, sample_local_git_repo: Path):
    from git import Repo as GitRepo

    # Add a passing pytest suite to the temporary local git repo and commit it
    tests_dir = sample_local_git_repo / "tests"
    tests_dir.mkdir(exist_ok=True)
    (tests_dir / "test_service.py").write_text(
        "from service import deduct\n\n"
        "def test_deduct_ok():\n"
        "    assert deduct(100, 30) == 70\n",
        encoding="utf-8",
    )
    g = GitRepo(str(sample_local_git_repo))
    g.index.add(["tests/test_service.py"])
    g.index.commit("test: add order deduct unit test")
    g.close()

    created = client.post(
        "/api/repos",
        json={"name": "reg-demo", "type": "Local Git", "address": str(sample_local_git_repo)},
    ).json()
    repo = created["repo"]

    res = client.post(
        "/api/capabilities/cap-regression/run",
        json={"repoId": repo["id"], "commitSha": repo["commits"][0]["sha"]},
    )
    assert res.status_code == 200
    r = res.json()["result"]
    assert r["status"] == "PASS"
    assert r["metrics"]["executed"] is True
    assert r["metrics"]["framework"] == "pytest"
    assert r["metrics"]["exit_code"] == 0


def test_guardrails_redaction_timeout_and_unknown_404(client: TestClient):
    raw = "API_KEY=sk-1234567890abcdef123456 password=secret999"
    redacted = redact_secrets(raw)
    assert "sk-1234567890abcdef123456" not in redacted
    assert "secret999" not in redacted
    assert len(scan_secret_leaks("+k = 'sk-abcdef1234567890abcd'")) == 1
    assert client.post("/api/capabilities/cap-missing/run", json={"diffText": "+x=1"}).status_code == 404


@pytest.mark.asyncio
async def test_timeout_and_worktree_cleanup(sample_local_git_repo: Path):
    async def _slow():
        await asyncio.sleep(5)

    val, err, _ = await run_with_timeout(_slow, timeout_sec=0.05)
    assert val is None and err is not None and "超时熔断" in err

    wt_path: Path | None = None
    async with checkout_readonly_worktree(str(sample_local_git_repo), "HEAD") as (tmp_dir, ok):
        wt_path = tmp_dir
        assert ok is True
    assert wt_path is not None and not wt_path.exists()


def test_all_18_capabilities_callable_with_mocked_llm(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    async def _fake_chat(**kwargs):
        user_content = kwargs["messages"][-1]["content"]
        if "Fact-Check Arbiter" in user_content:
            payload = {"verified_ids": ["dual-a-1"], "dismissed_ids": [], "summary": "已核验"}
        elif "Acceptance Criteria" in user_content:
            payload = {"summary": "验收通过", "criteria": [{"id": "AC-1", "requirement": "防负余额", "status": "MET", "note": "已实现"}], "findings": []}
        elif "AI Evaluation Judge" in user_content:
            payload = {"score": 0.92, "summary": "指标通过", "findings": []}
        else:
            payload = {
                "summary": "审查完成",
                "partitions": [{"class": "valid", "input_case": "amount=10", "expected": "ok", "covered": True}],
                "boundaries": [],
                "scenarios": [{"flow": "main", "name": "正常扣款", "steps_desc": "balance>=amount"}],
                "testcases": [],
                "impacted_modules": ["order"],
                "findings": [],
            }
        return {"ok": True, "content": json.dumps(payload, ensure_ascii=False), "reasoning": "", "latencyMs": 15, "usage": {}, "model": kwargs["model_name"], "error": None}

    for mod in (
        "app.capabilities.review_caps.chat_completion",
        "app.capabilities.blackbox_caps.chat_completion",
        "app.capabilities.integration_caps.chat_completion",
        "app.capabilities.acceptance_caps.chat_completion",
        "app.capabilities.ai_eval_caps.chat_completion",
    ):
        monkeypatch.setattr(mod, _fake_chat)

    all_caps = [c["id"] for c in client.get("/api/capabilities").json()]
    for cid in all_caps:
        res = client.post(
            f"/api/capabilities/{cid}/run",
            json={
                "diffText": "+balance = max(0, balance - amount)",
                "changedFiles": ["order.py"],
                "requirementsText": "AC-1: 余额不可为负",
                "primaryModel": "deepseek-flash",
                "candidateModels": ["deepseek-v4-pro"],
            },
        )
        assert res.status_code == 200, f"{cid} failed: {res.text}"
        assert res.json()["result"]["status"] in ("PASS", "WARN", "BLOCK", "SKIPPED")


def test_ai_judge_refuses_fail_open_and_report_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    async def _garbled(**_kwargs):
        return {"ok": True, "content": "invalid output", "reasoning": "", "latencyMs": 5, "usage": {}, "model": "m1", "error": None}

    monkeypatch.setattr("app.capabilities.ai_eval_caps.chat_completion", _garbled)
    r = client.post("/api/capabilities/cap-rag-faith/run", json={"diffText": "+p='x'", "evalMode": "同步评测"})
    assert r.status_code == 200
    assert r.json()["result"]["status"] == "ERROR"

    rendered = render_report_markdown("{% bad {{ repo_name }}", {"repo_name": "demo"})
    assert "模板回退渲染" in rendered
    saved = persist_report_file("# ok", str(tmp_path / "r"), "demo", "abc1234", "run-9")
    assert saved.exists()
    assert extract_json_block('prefix ```json\n{"k": 1}\n```') == {"k": 1}


def test_real_sca_engine_and_cap_sca_vulnerability_detection(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    # Populate multi-ecosystem manifests (Python + npm + Go) with wildcard hygiene issue
    (sample_local_git_repo / "requirements.txt").write_text(
        "fastapi==0.100.0\nrequests\n",
        encoding="utf-8",
    )
    (sample_local_git_repo / "package.json").write_text(
        json.dumps({"name": "demo", "dependencies": {"lodash": "4.17.20", "bad-pkg": "*"}}),
        encoding="utf-8",
    )
    (sample_local_git_repo / "go.mod").write_text(
        "module example.com/demo\n\ngo 1.22\n\nrequire github.com/gin-gonic/gin v1.9.0\n",
        encoding="utf-8",
    )

    discovered = discover_project_dependencies(sample_local_git_repo)
    assert len(discovered["manifests"]) == 3
    dep_names = {(d["ecosystem"], d["name"]) for d in discovered["dependencies"]}
    assert ("PyPI", "fastapi") in dep_names
    assert ("npm", "lodash") in dep_names
    assert ("Go", "github.com/gin-gonic/gin") in dep_names
    assert any("通配符" in h["title"] for h in discovered["hygiene"])

    # Mock OSV batch query to keep CI 100% offline & deterministic while verifying CVE blocking
    async def _fake_osv(deps, **_kwargs):
        return {
            "online": True,
            "queried": len(deps),
            "vulnerabilities": [
                {
                    "id": "GHSA-demo-0001",
                    "cve": "CVE-2021-23337",
                    "severity": "P0",
                    "ecosystem": "npm",
                    "package": "lodash",
                    "version": "4.17.20",
                    "source": "package.json",
                    "summary": "Command injection vulnerability in lodash template.",
                }
            ],
            "error": None,
        }

    monkeypatch.setattr("app.capabilities.review_caps.query_osv_vulnerabilities", _fake_osv)
    created = client.post(
        "/api/repos",
        json={"name": "sca-demo", "type": "Local Git", "address": str(sample_local_git_repo)},
    )
    repo_id = created.json()["repo"]["id"]

    res = client.post("/api/capabilities/cap-sca/run", json={"repoId": repo_id})
    assert res.status_code == 200
    body = res.json()["result"]
    assert body["status"] == "BLOCK"
    assert body["metrics"]["cve_count"] == 1
    assert any("CVE-2021-23337" in f["title"] for f in body["findings"])


@pytest.mark.asyncio
async def test_real_perf_engine_and_cap_perf_sla_enforcement(client: TestClient):
    class _FastHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path == "/fail":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"err")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, format, *args):  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _FastHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # 1. Direct async perf engine check
        raw = await run_http_perf_baseline(
            url=f"http://127.0.0.1:{port}/health",
            concurrency=4,
            total_requests=16,
        )
        assert raw["total_requests"] == 16
        assert raw["succeeded"] == 16
        assert raw["error_rate_pct"] == 0.0
        assert raw["rps"] > 0
        assert raw["p95_ms"] >= raw["p50_ms"]

        # 2. Capability PASS under normal SLA
        pass_res = client.post(
            "/api/capabilities/cap-perf/run",
            json={
                "extraParams": {
                    "perf": {
                        "url": f"http://127.0.0.1:{port}/health",
                        "concurrency": 4,
                        "total_requests": 12,
                        "max_p95_ms": 2000,
                        "max_error_rate_pct": 1.0,
                    }
                }
            },
        )
        assert pass_res.status_code == 200
        assert pass_res.json()["result"]["status"] == "PASS"

        # 3. Capability BLOCK when 500 error rate exceeds SLA
        block_res = client.post(
            "/api/capabilities/cap-perf/run",
            json={
                "extraParams": {
                    "perf": {
                        "url": f"http://127.0.0.1:{port}/fail",
                        "concurrency": 2,
                        "total_requests": 6,
                        "max_error_rate_pct": 0.0,
                    }
                }
            },
        )
        assert block_res.status_code == 200
        assert block_res.json()["result"]["status"] == "BLOCK"
        assert block_res.json()["result"]["metrics"]["error_rate_pct"] == 100.0
    finally:
        server.shutdown()
        server.server_close()


def test_agent_tool_strict_mode_blocks_unauthorized_extra_tool_calls(client: TestClient):
    res = client.post(
        "/api/capabilities/cap-agent-tool/run",
        json={
            "extraParams": {
                "agent_trajectories": [
                    {
                        "input": "Query order #1001",
                        "actual_output": "Queried order and also ran shell",
                        "tools_called": [
                            {"name": "get_order", "args": {"id": 1001}},
                            {"name": "unauthorized_shell_exec", "args": {"cmd": "id"}},
                        ],
                        "expected_tools": [{"name": "get_order", "args": {"id": 1001}}],
                    }
                ]
            }
        },
    )
    assert res.status_code == 200
    body = res.json()["result"]
    assert body["status"] in ("BLOCK", "WARN")
    assert body["metrics"]["tool_accuracy"] < 0.85


def test_concurrency_live_http_burst_probe_detects_oversell_race(client: TestClient):
    import http.server
    import socketserver
    import threading
    import time

    state = {"stock": 1}

    class _RaceHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            cur = state["stock"]
            if cur > 0:
                time.sleep(0.02)
                state["stock"] = cur - 1
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            else:
                self.send_response(409)
                self.end_headers()

        def log_message(self, format, *args):  # noqa: A002, ARG002
            return

    class _Srv(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True

    srv = _Srv(("127.0.0.1", 0), _RaceHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = client.post(
            "/api/capabilities/cap-concurrency/run",
            json={
                "extraParams": {
                    "concurrency_target": {
                        "url": f"http://127.0.0.1:{port}/deduct",
                        "method": "POST",
                        "workers": 6,
                        "expect_max_success": 1,
                    }
                }
            },
        )
        assert r.status_code == 200
        out = r.json()["result"]
        assert out["status"] == "BLOCK"
        assert out["metrics"]["success_2xx"] > 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_openapi_nested_discovery_and_sca_lockfile_precedence(tmp_path: Path):
    from app.engines.contract_fuzz_engine import discover_openapi_spec
    from app.engines.sca_engine import discover_project_dependencies

    # Nested non-root OpenAPI spec discovery (e.g., VAmPI openapi_specs/openapi3.yml)
    spec_dir = tmp_path / "openapi_specs"
    spec_dir.mkdir(parents=True)
    spec_file = spec_dir / "openapi3.yml"
    spec_file.write_text("openapi: 3.0.3\ninfo:\n  title: Demo\n  version: '1.0'\npaths:\n  /ping:\n    get: {}\n", encoding="utf-8")
    assert discover_openapi_spec(tmp_path) == spec_file

    # Lockfile versions take precedence over package.json caret lower bounds
    (tmp_path / "package.json").write_text('{"dependencies": {"vite": "^6.0.5"}}', encoding="utf-8")
    (tmp_path / "package-lock.json").write_text(
        '{"packages": {"node_modules/vite": {"version": "6.4.6"}}}',
        encoding="utf-8",
    )
    discovered = discover_project_dependencies(tmp_path)
    vite_versions = [d["version"] for d in discovered["dependencies"] if d["name"] == "vite"]
    assert vite_versions == ["6.4.6"]
