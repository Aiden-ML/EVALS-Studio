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
