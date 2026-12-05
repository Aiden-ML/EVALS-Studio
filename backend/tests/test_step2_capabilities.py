"""Comprehensive pytest suite for Step 2: guardrails, sandbox runner, reporter, and all 9 atomic capabilities."""

import json
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.core.guardrails import redact_secrets, scan_secret_leaks
from app.core.reporter import persist_report_file, render_report_markdown
from app.services.sandbox_service import checkout_readonly_worktree, execute_declarative_suite


def test_list_capabilities_matches_frontend_contract(client: TestClient):
    res = client.get("/api/capabilities")
    assert res.status_code == 200
    caps = res.json()
    assert len(caps) == 9
    expected_ids = {
        "cap-dual",
        "cap-fact",
        "cap-lint",
        "cap-eq",
        "cap-bound",
        "cap-sql",
        "cap-rag-ret",
        "cap-rag-faith",
        "cap-agent-tool",
    }
    assert {c["id"] for c in caps} == expected_ids

    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    assert len(boot.json()["capabilities"]) == 9


def test_guardrails_secret_redaction_and_leak_scan():
    raw = "export API_KEY=sk-1234567890abcdef123456\npassword=superSecret999\n"
    redacted = redact_secrets(raw)
    assert "sk-1234567890abcdef123456" not in redacted
    assert "superSecret999" not in redacted

    diff = "+token = 'sk-abcdef1234567890abcd'\n-old_key = 'sk-removed1234567890'\n"
    hits = scan_secret_leaks(diff)
    assert len(hits) == 1
    assert "REDACTED" in hits[0]["snippet"]


def test_cap_lint_detects_secret_and_debug_residue(client: TestClient, tmp_path: Path):
    diff_text = (
        "+const apiKey = 'sk-1234567890abcdef123456';\n"
        "+console.log('debug leak');\n"
    )
    res = client.post(
        "/api/capabilities/cap-lint/run",
        json={
            "diffText": diff_text,
            "changedFiles": ["src/auth.ts"],
            "persistReport": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    result = data["result"]
    assert result["status"] == "BLOCK"
    assert result["metrics"]["secret_leaks"] == 1
    assert result["metrics"]["debug_residues"] == 1
    assert data["reportPath"] is not None
    report_file = Path(data["reportPath"])
    assert report_file.exists()
    saved_md = report_file.read_text(encoding="utf-8")
    assert "sk-1234567890abcdef123456" not in saved_md
    assert "BLOCK" in saved_md


@pytest.mark.asyncio
async def test_declarative_sql_runner_and_readonly_worktree(sample_local_git_repo: Path):
    # 1. Verify SQL suite passes valid constraints and catches failed assertions
    suite = {
        "testcases": [
            {
                "name": "order-balance-guard",
                "steps": [
                    {
                        "type": "sql",
                        "query": "CREATE TABLE wallet (id INT PRIMARY KEY, balance INT CHECK(balance >= 0)); INSERT INTO wallet VALUES (1, 100);",
                    },
                    {
                        "type": "sql",
                        "query": "UPDATE wallet SET balance = balance - 150 WHERE id = 1;",
                        "expect_error": True,
                    },
                    {
                        "type": "sql",
                        "query": "SELECT * FROM wallet WHERE id = 1 AND balance = 100;",
                        "expect_row_count": 1,
                    },
                ],
            },
            {
                "name": "intentional-fail-probe",
                "steps": [
                    {"type": "sql", "query": "SELECT * FROM wallet WHERE balance < 0;", "expect_row_count": 1}
                ],
            },
        ]
    }
    report = await execute_declarative_suite(suite)
    assert report["total"] == 2
    assert report["passed"] == 1
    assert report["failed"] == 1

    # 2. Verify readonly detached worktree checkout & cleanup
    wt_path: Path | None = None
    async with checkout_readonly_worktree(str(sample_local_git_repo), "HEAD") as (tmp_dir, ok):
        wt_path = tmp_dir
        assert ok is True
        assert (tmp_dir / "service.py").exists()
    assert wt_path is not None and not wt_path.exists()


def test_all_llm_backed_capabilities_via_mocked_gateway(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    async def _fake_chat(**kwargs):
        user_content = kwargs["messages"][-1]["content"]
        if "Fact-Check Arbiter" in user_content:
            payload = {"verified_ids": ["dual-a-1"], "dismissed_ids": ["dual-b-1"], "summary": "确认 1 项真实风险，剔除 1 项误报"}
        elif "Equivalence Partitioning" in user_content:
            payload = {
                "summary": "完成 4 组等价类划分",
                "partitions": [{"class": "invalid", "input_case": "amount=-10", "expected": "400", "covered": False}],
                "findings": [{"severity": "P1", "file_path": "service.py", "title": "未校验负金额", "description": "缺少负数校验", "suggestion": "补充 amount > 0"}],
            }
        elif "Boundary Value Analysis" in user_content:
            payload = {
                "summary": "边界探测完成",
                "boundaries": [{"target": "amount", "probe_value": "0", "risk": "HIGH"}],
                "findings": [],
            }
        elif "SQLite" in user_content:
            payload = {
                "summary": "SQL 事务校验通过",
                "testcases": [
                    {
                        "name": "sql-smoke",
                        "steps": [
                            {"type": "sql", "query": "CREATE TABLE t (v INT); INSERT INTO t VALUES (1);"},
                            {"type": "sql", "query": "SELECT v FROM t;", "expect_row_count": 1},
                        ],
                    }
                ],
                "findings": [],
            }
        elif "AI Evaluation Judge" in user_content:
            payload = {"score": 0.91, "summary": "指标高于基线阈值", "findings": []}
        else:
            payload = {
                "summary": "检测到并发扣款锁顺序风险",
                "findings": [
                    {
                        "severity": "P0",
                        "file_path": "service.py",
                        "title": "并发扣款死锁风险",
                        "description": "交叉加锁可能导致事务死锁",
                        "evidence": "service.py:L2",
                        "suggestion": "按主键升序加锁",
                    }
                ],
            }
        return {
            "ok": True,
            "content": json.dumps(payload, ensure_ascii=False),
            "reasoning": "",
            "latencyMs": 42,
            "usage": {},
            "model": kwargs["model_name"],
            "error": None,
        }

    monkeypatch.setattr("app.capabilities.review_caps.chat_completion", _fake_chat)
    monkeypatch.setattr("app.capabilities.integration_caps.chat_completion", _fake_chat)
    monkeypatch.setattr("app.capabilities.ai_eval_caps.chat_completion", _fake_chat)

    # Register two models so cross-evaluation exercises both
    client.post(
        "/api/models/batch",
        json={
            "items": [
                {"name": "deepseek-flash", "provider": "deepseek", "providerLabel": "DeepSeek", "enabled": True, "apiKey": "sk-test-111111111111"},
                {"name": "deepseek-v4-pro", "provider": "deepseek", "providerLabel": "DeepSeek", "enabled": True, "apiKey": "sk-test-222222222222"},
            ]
        },
    )

    # 1. cap-dual
    dual_res = client.post(
        "/api/capabilities/cap-dual/run",
        json={"diffText": "+balance = balance - amount", "changedFiles": ["service.py"]},
    )
    assert dual_res.status_code == 200
    dual_data = dual_res.json()["result"]
    assert dual_data["status"] == "BLOCK"
    assert dual_data["metrics"]["consensus_rate"] == 100.0

    # 2. cap-fact with prior findings
    fact_res = client.post(
        "/api/capabilities/cap-fact/run",
        json={
            "diffText": "+balance = balance - amount",
            "priorFindings": [
                {"id": "dual-a-1", "capability_id": "cap-dual", "severity": "P0", "title": "死锁", "description": "d"},
                {"id": "dual-b-1", "capability_id": "cap-dual", "severity": "P2", "title": "误报", "description": "fp"},
            ],
        },
    )
    assert fact_res.status_code == 200
    assert fact_res.json()["result"]["metrics"]["dismissed_false_positives"] == 1

    # 3. cap-eq, cap-bound, cap-sql
    for cid in ("cap-eq", "cap-bound", "cap-sql"):
        r = client.post(f"/api/capabilities/{cid}/run", json={"diffText": "+return balance - amount"})
        assert r.status_code == 200
        assert r.json()["result"]["status"] in ("PASS", "WARN", "BLOCK")

    # 4. cap-rag-ret, cap-rag-faith, cap-agent-tool
    for cid in ("cap-rag-ret", "cap-rag-faith", "cap-agent-tool"):
        r = client.post(
            f"/api/capabilities/{cid}/run",
            json={"diffText": "+chunk_size = 512", "evalMode": "交叉评测"},
        )
        assert r.status_code == 200
        assert r.json()["result"]["status"] == "PASS"
        assert r.json()["result"]["metrics"]["judges_count"] == 2


def test_report_renderer_and_persistence(tmp_path: Path):
    md = render_report_markdown(
        "# {{ repo_name }} ({{ commit_sha }})\n{{ sandbox_results }}\nVerdict: {{ block_status }}",
        {
            "repo_name": "order-service",
            "commit_sha": "abc1234",
            "sandbox_results": "leaked sk-1234567890abcdef123456",
            "block_status": "PASS 通过",
        },
    )
    assert "order-service" in md
    assert "sk-1234567890abcdef123456" not in md

    saved = persist_report_file(md, str(tmp_path / "reports"), "order-service", "abc1234", "run-1")
    assert saved.exists()
    assert saved.read_text(encoding="utf-8") == md


def test_unknown_capability_returns_404(client: TestClient):
    res = client.post("/api/capabilities/cap-does-not-exist/run", json={"diffText": "+x = 1"})
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_guardrails_timeout_and_exception_isolation():
    import asyncio
    from app.capabilities.base import EvalContext, ModelEndpoint
    from app.capabilities.registry import execute_capability
    from app.core.guardrails import run_with_timeout

    async def _slow_task():
        await asyncio.sleep(5.0)
        return "never"

    res, err, _ms = await run_with_timeout(_slow_task, timeout_sec=0.05)
    assert res is None
    assert err is not None and "超时熔断" in err

    async def _crashing_task():
        raise RuntimeError("boom with sk-secret1234567890abcdef")

    res2, err2, _ms2 = await run_with_timeout(_crashing_task, timeout_sec=1.0)
    assert res2 is None
    assert err2 is not None and "sk-secret1234567890abcdef" not in err2

    ctx = EvalContext(
        run_id="r-missing",
        repo_id="repo-x",
        repo_name="x",
        primary_model=ModelEndpoint(name="m1"),
    )
    missing_res = await execute_capability("cap-unknown", ctx)
    assert missing_res.status == "ERROR"


def test_dual_review_dispute_and_partial_model_failure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    call_idx = {"n": 0}

    async def _dispute_chat(**kwargs):
        call_idx["n"] += 1
        if call_idx["n"] == 1:
            payload = {
                "summary": "A 发现并发风险",
                "findings": [
                    {"severity": "P1", "file_path": "a.py", "title": "锁顺序隐患", "description": "desc A", "suggestion": "fix A"}
                ],
            }
        else:
            payload = {
                "summary": "B 发现空指针风险",
                "findings": [
                    {"severity": "P2", "file_path": "b.py", "title": "未判空访问", "description": "desc B", "suggestion": "fix B"}
                ],
            }
        return {"ok": True, "content": json.dumps(payload, ensure_ascii=False), "reasoning": "", "latencyMs": 10, "usage": {}, "model": kwargs["model_name"], "error": None}

    monkeypatch.setattr("app.capabilities.review_caps.chat_completion", _dispute_chat)
    res = client.post(
        "/api/capabilities/cap-dual/run",
        json={"diffText": "+x = y.z", "primaryModel": "m-a", "candidateModels": ["m-b"]},
    )
    assert res.status_code == 200
    r = res.json()["result"]
    assert r["status"] == "WARN"
    assert r["metrics"]["total_findings"] == 2
    assert r["metrics"]["consensus_count"] == 0
    assert r["metrics"]["disputed_count"] == 2
    assert r["metrics"]["consensus_rate"] == 0.0

    # Partial failure: reviewer A fails, reviewer B succeeds -> graceful degradation (no crash)
    call_idx["n"] = 0

    async def _partial_fail_chat(**kwargs):
        call_idx["n"] += 1
        if call_idx["n"] == 1:
            return {"ok": False, "content": "", "reasoning": "", "latencyMs": 5, "usage": {}, "model": kwargs["model_name"], "error": "429 rate limited"}
        return {
            "ok": True,
            "content": json.dumps({"summary": "B 正常完成", "findings": []}, ensure_ascii=False),
            "reasoning": "",
            "latencyMs": 12,
            "usage": {},
            "model": kwargs["model_name"],
            "error": None,
        }

    monkeypatch.setattr("app.capabilities.review_caps.chat_completion", _partial_fail_chat)
    res2 = client.post(
        "/api/capabilities/cap-dual/run",
        json={"diffText": "+x = 1", "primaryModel": "m-a", "candidateModels": ["m-b"]},
    )
    assert res2.status_code == 200
    assert res2.json()["result"]["status"] == "PASS"


@pytest.mark.asyncio
async def test_declarative_http_assertions_pass_and_fail(monkeypatch: pytest.MonkeyPatch):
    import httpx

    class _FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method: str, url: str, **kwargs):
            return _FakeResp(200 if url.endswith("/ok") else 500)

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    suite = {
        "testcases": [
            {"name": "http-ok", "steps": [{"type": "http", "method": "GET", "url": "/ok", "expect_status": 200}]},
            {"name": "http-fail", "steps": [{"type": "http", "method": "POST", "url": "/boom", "expect_status": 200}]},
        ]
    }
    report = await execute_declarative_suite(suite, base_url="http://mock.local")
    assert report["total"] == 2
    assert report["passed"] == 1
    assert report["failed"] == 1


def test_full_chain_repo_commit_attachment_skill_and_custom_report_dir(
    client: TestClient,
    sample_local_git_repo: Path,
    isolated_env: dict[str, Path],
    tmp_path: Path,
):
    custom_dir = tmp_path / "custom_repo_reports"

    # Put a project-local skill inside the sample git repo
    skill_dir = sample_local_git_repo / ".skills" / "order-guard"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: order-guard\ndescription: Order guard skill\n---\nAlways check balance >= 0.\n",
        encoding="utf-8",
    )

    # 1. Bind real local repo with custom report dir
    created = client.post(
        "/api/repos",
        json={
            "name": "order-chain",
            "type": "Local Git",
            "address": str(sample_local_git_repo),
            "customReportDir": str(custom_dir),
        },
    ).json()
    repo = created["repo"]
    sha = repo["commits"][0]["sha"]

    # 2. Upload requirement attachment
    att = client.post(
        "/api/attachments",
        data={"repoId": repo["id"]},
        files={"file": ("order_req.md", b"# Order Req\nBalance must never go negative.", "text/markdown")},
    ).json()

    # 3. Run cap-lint referencing real repoId + commitSha + attachmentIds + persistReport
    run_res = client.post(
        "/api/capabilities/cap-lint/run",
        json={
            "repoId": repo["id"],
            "branch": "feat/guard",
            "commitSha": sha,
            "attachmentIds": [att["id"]],
            "persistReport": True,
            "reportTemplateId": "rtpl-1",
        },
    )
    assert run_res.status_code == 200
    body = run_res.json()
    assert body["result"]["metrics"]["changed_files_count"] >= 1
    assert body["result"]["metrics"]["skills_loaded"] >= 1
    assert body["reportPath"] is not None
    saved_path = Path(body["reportPath"])
    assert saved_path.exists()
    assert custom_dir.resolve() in saved_path.parents


def test_report_fallback_on_broken_jinja_and_json_extractor():
    from app.services.llm_service import extract_json_block

    # Broken Jinja2 template syntax falls back safely instead of crashing
    rendered = render_report_markdown("{% invalid syntax {{ repo_name }}", {"repo_name": "demo"})
    assert "模板回退渲染" in rendered

    # JSON extractor edge cases
    assert extract_json_block('{"a": 1}') == {"a": 1}
    assert extract_json_block('Here is result:\n```json\n{"score": 0.9}\n```\nThanks!') == {"score": 0.9}
    assert extract_json_block('前缀说明 {"items": [1, 2]} 结束') == {"items": [1, 2]}
    assert extract_json_block("not json at all") is None


def test_ai_judge_refuses_fail_open_on_malformed_output(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    async def _garbled_chat(**kwargs):
        return {
            "ok": True,
            "content": "not valid json and no score",
            "reasoning": "",
            "latencyMs": 10,
            "usage": {},
            "model": kwargs["model_name"],
            "error": None,
        }

    monkeypatch.setattr("app.capabilities.ai_eval_caps.chat_completion", _garbled_chat)
    res = client.post(
        "/api/capabilities/cap-rag-faith/run",
        json={"diffText": "+prompt = 'x'", "primaryModel": "m1", "evalMode": "同步评测"},
    )
    assert res.status_code == 200
    assert res.json()["result"]["status"] == "ERROR"
