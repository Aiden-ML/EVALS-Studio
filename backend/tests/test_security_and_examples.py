"""Security hardening, API auth guard, and examples/skills validation tests."""

import json

import pytest
import yaml
from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT, Settings, settings
from app.core.guardrails import validate_outbound_url, validate_report_dir
from app.engines.contract_fuzz_engine import validate_openapi_document
from app.services.workspace_service import scan_skills


def test_env_aliases_load_documented_security_flags(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EVALS_API_TOKEN", "alias-token-check")
    monkeypatch.setenv("EVALS_ENABLE_API_DOCS", "false")
    loaded = Settings(_env_file=None)
    assert loaded.api_token == "alias-token-check"
    assert loaded.enable_api_docs is False


def test_optional_api_token_middleware_prevents_naked_exposure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "api_token", "evals-secret-token-2026")

    # Health check stays accessible for readiness probes
    assert client.get("/api/health").status_code == 200

    # Protected routes reject missing or wrong tokens with 401
    assert client.get("/api/bootstrap").status_code == 401
    assert client.get("/api/capabilities", headers={"Authorization": "Bearer wrong"}).status_code == 401

    # Valid Bearer, X-API-Key, or SSE query token are accepted
    assert (
        client.get("/api/capabilities", headers={"Authorization": "Bearer evals-secret-token-2026"}).status_code
        == 200
    )
    assert client.get("/api/capabilities", headers={"X-API-Key": "evals-secret-token-2026"}).status_code == 200
    assert client.get("/api/capabilities?token=evals-secret-token-2026").status_code == 200


def test_report_dir_and_ssrf_guardrails(client: TestClient):
    # Path traversal and system directories blocked
    with pytest.raises(ValueError):
        validate_report_dir("../../etc/evil")
    with pytest.raises(ValueError):
        validate_report_dir("/etc/evals")
    with pytest.raises(ValueError):
        validate_report_dir("C:\\Windows\\System32\\reports")
    assert validate_report_dir("D:\\Reports\\evals-demo") == "D:\\Reports\\evals-demo"

    # API settings endpoint enforces report dir guardrail
    bad = client.patch("/api/settings", json={"defaultReportDir": "../../../etc"})
    assert bad.status_code == 400

    # SSRF cloud metadata, IPv4-mapped IPv6 link-local, unspecified, and non-HTTP schemes blocked
    for bad_url in (
        "file:///etc/passwd",
        "http://169.254.169.254/latest/meta-data/",
        "http://169.254.10.20/internal",
        "http://[::ffff:169.254.169.254]/latest/meta-data/",
        "http://[fe80::1]/",
        "http://0.0.0.0:8000/",
        "http://metadata.google.internal/computeMetadata/v1/",
    ):
        with pytest.raises(ValueError):
            validate_outbound_url(bad_url)
    assert validate_outbound_url("http://127.0.0.1:8000/api/health") == "http://127.0.0.1:8000/api/health"

    # Model gateway rejects SSRF metadata URLs cleanly with 400
    ssrf_fetch = client.post(
        "/api/models/fetch",
        json={"provider": "custom", "baseUrl": "http://169.254.169.254/latest/meta-data", "apiKey": "sk-test"},
    )
    assert ssrf_fetch.status_code == 400
    ssrf_batch = client.post(
        "/api/models/batch",
        json={
            "items": [
                {
                    "name": "evil-model",
                    "provider": "custom",
                    "providerLabel": "Custom",
                    "baseUrl": "file:///etc/passwd",
                    "apiKey": "sk-test",
                }
            ]
        },
    )
    assert ssrf_batch.status_code == 400


def test_examples_directory_and_builtin_skills_are_valid():
    examples_dir = PROJECT_ROOT / "examples"
    assert (examples_dir / "README.md").exists()

    # Validate OpenAPI demo contract
    oa_res = validate_openapi_document(examples_dir / "openapi-order-service.yaml")
    assert oa_res["valid"] is True
    assert oa_res["endpoints"] == 2

    # Validate declarative integration YAML suite
    suite = yaml.safe_load((examples_dir / "integration-suite.yaml").read_text(encoding="utf-8"))
    assert isinstance(suite, dict) and len(suite.get("testcases") or []) >= 1

    # Validate RAG & Agent evaluation dataset JSON
    dataset = json.loads((examples_dir / "rag-eval-samples.json").read_text(encoding="utf-8"))
    assert len(dataset.get("rag_samples") or []) >= 1
    assert len(dataset.get("agent_samples") or []) >= 1

    # Validate sample PRD exists
    prd = (examples_dir / "sample-prd.md").read_text(encoding="utf-8")
    assert "AC-1" in prd and "AC-4" in prd

    # Verify built-in workspace skills discover cleanly
    skills = scan_skills()
    skill_ids = {s["id"] for s in skills}
    assert {"security-audit", "open-code-review", "release-hygiene", "technical-writing"}.issubset(skill_ids)


@pytest.mark.asyncio
async def test_jinja2_ssti_git_flag_injection_suite_ssrf_and_archive_404(client: TestClient):
    from app.core.reporter import render_report_markdown
    from app.services.git_service import get_commit_diff, parse_github_owner_repo
    from app.services.sandbox_service import execute_declarative_suite

    # 1. Jinja2 SSTI / RCE attempt must be blocked by ImmutableSandboxedEnvironment
    ssti_out = render_report_markdown(
        "{{ ''.__class__.__mro__[1].__subclasses__() }}",
        {"repo_name": "demo"},
    )
    assert "模板渲染异常" in ssti_out
    assert "Popen" not in ssti_out and "subclasses" not in ssti_out

    # 2. Git flag injection & malformed owner/repo rejected
    with pytest.raises(ValueError):
        await get_commit_diff("r1", "Local Git", ".", "--upload-pack=calc.exe")
    assert parse_github_owner_repo("https://github.com/owner/repo?x=1") is None

    # 3. Declarative HTTP suite blocks SSRF metadata targets
    suite_res = await execute_declarative_suite(
        {
            "testcases": [
                {
                    "name": "ssrf-attempt",
                    "steps": [{"type": "http", "method": "GET", "url": "http://169.254.169.254/latest/meta-data/"}],
                }
            ]
        }
    )
    assert suite_res["failed"] == 1
    assert "SSRF" in suite_res["cases"][0]["logs"][0]

    # 4. Missing repo/archive endpoints return consistent 404
    assert client.post("/api/conversations", json={"repoId": "repo-does-not-exist", "title": "t"}).status_code == 404
    assert client.post("/api/archive/repos/repo-does-not-exist/restore").status_code == 404
    assert client.delete("/api/archive/repos/repo-does-not-exist").status_code == 404
