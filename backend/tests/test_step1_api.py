"""Comprehensive API and service tests for Step 1 foundation."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.services import llm_service
from app.services.workspace_service import scan_skills


def test_health_and_settings_persistence(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    patch_res = client.patch("/api/settings", json={"defaultReportDir": "D:\\CustomReports"})
    assert patch_res.status_code == 200
    assert patch_res.json()["defaultReportDir"] == "D:\\CustomReports"

    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    assert boot.json()["defaultReportDir"] == "D:\\CustomReports"


def test_local_git_repo_lifecycle_and_real_diff(client: TestClient, sample_local_git_repo: Path):
    # Blank fields must be rejected
    bad = client.post("/api/repos", json={"name": "  ", "type": "Local Git", "address": ""})
    assert bad.status_code == 400

    # Bind real local Git repository
    created = client.post(
        "/api/repos",
        json={
            "name": "sample-order",
            "type": "Local Git",
            "address": str(sample_local_git_repo),
        },
    )
    assert created.status_code == 200
    payload = created.json()
    assert payload["warning"] is None
    repo = payload["repo"]
    assert "feat/guard" in repo["branches"]
    assert "main" in repo["branches"]
    assert len(repo["commits"]) >= 2

    # Fetch real commit diff
    latest_sha = repo["commits"][0]["sha"]
    diff_res = client.get(f"/api/repos/{repo['id']}/commits/{latest_sha}/diff")
    assert diff_res.status_code == 200
    diff_data = diff_res.json()
    assert "service.py" in diff_data["changedFiles"]
    assert "insufficient balance" in diff_data["diffText"]
    assert diff_data["stats"]["insertions"] > 0

    # Pin, update custom report dir, sync, archive, restore, and delete
    upd = client.patch(
        f"/api/repos/{repo['id']}",
        json={"pinned": True, "customReportDir": "D:\\Reports\\sample-order"},
    )
    assert upd.status_code == 200
    assert upd.json()["repo"]["pinned"] is True
    assert upd.json()["repo"]["customReportDir"] == "D:\\Reports\\sample-order"

    synced = client.post(f"/api/repos/{repo['id']}/sync")
    assert synced.status_code == 200
    assert len(synced.json()["repo"]["commits"]) >= 2

    assert client.post(f"/api/repos/{repo['id']}/archive").status_code == 200
    archived = client.get("/api/archive").json()
    assert any(g["repoId"] == repo["id"] and g["wholeRepoArchived"] for g in archived)

    assert client.post(f"/api/archive/repos/{repo['id']}/restore").status_code == 200
    active_repos = client.get("/api/repos").json()
    assert any(r["id"] == repo["id"] for r in active_repos)

    assert client.delete(f"/api/repos/{repo['id']}").status_code == 200
    assert all(r["id"] != repo["id"] for r in client.get("/api/repos").json())


def test_models_crud_masking_and_connectivity(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Create model with secret API key and verify response NEVER leaks raw key
    raw_secret = "sk-test-1234567890abcdef"
    created = client.post(
        "/api/models/batch",
        json={
            "items": [
                {
                    "name": "deepseek-flash",
                    "provider": "deepseek",
                    "providerLabel": "DeepSeek",
                    "enabled": True,
                    "apiKey": raw_secret,
                }
            ]
        },
    )
    assert created.status_code == 200
    models = created.json()
    assert len(models) == 1
    model = models[0]
    assert model["hasApiKey"] is True
    assert model["apiKeyMasked"] == "sk-tes...cdef"
    assert raw_secret not in created.text

    # Toggle enabled flag
    toggled = client.patch(f"/api/models/{model['id']}/toggle")
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is False

    # Mock remote connectivity check
    async def _fake_test(**kwargs):
        return {
            "ok": True,
            "latencyMs": 128,
            "model": kwargs["model_name"],
            "replyPreview": "OK",
            "error": None,
        }

    monkeypatch.setattr("app.routers.models.test_model_connection", _fake_test)
    tested = client.post(f"/api/models/{model['id']}/test")
    assert tested.status_code == 200
    assert tested.json()["ok"] is True
    assert tested.json()["latencyMs"] == 128

    # Normalize custom baseUrl helper
    assert (
        llm_service.normalize_base_url("custom", "https://proxy.local/v1/chat/completions")
        == "https://proxy.local/v1"
    )

    assert client.delete(f"/api/models/{model['id']}").status_code == 200


def test_templates_conversations_and_archive(client: TestClient, sample_local_git_repo: Path):
    # Upsert, toggle, and delete EvalTemplate
    etpl = {
        "id": "etpl-test-1",
        "name": "并发回归模板",
        "tags": ["并发", "回归"],
        "desc": "自动化回归",
        "enabled": True,
        "hierarchyMode": "3级",
        "inheritChatModel": True,
        "primaryModel": "deepseek-flash",
        "candidateModels": ["deepseek-v4-pro"],
        "evalMode": "交叉评测",
        "layers": [["cap-dual"], ["cap-eq", "cap-sql"], ["cap-fact"]],
        "boundReportTemplateId": "rtpl-test-1",
    }
    assert client.put("/api/templates/eval/etpl-test-1", json=etpl).status_code == 200
    toggled_e = client.patch("/api/templates/eval/etpl-test-1/toggle")
    assert toggled_e.status_code == 200
    assert toggled_e.json()["enabled"] is False
    assert client.delete("/api/templates/eval/etpl-test-1").status_code == 200

    # Upsert, toggle, and delete ReportTemplate
    rtpl = {
        "id": "rtpl-test-1",
        "name": "自定义缺陷单",
        "tags": ["自定义"],
        "enabled": True,
        "markdown": "# 报告\n{{ sandbox_results }}",
    }
    assert client.put("/api/templates/report/rtpl-test-1", json=rtpl).status_code == 200
    toggled_r = client.patch("/api/templates/report/rtpl-test-1/toggle")
    assert toggled_r.status_code == 200
    assert toggled_r.json()["enabled"] is False
    assert client.delete("/api/templates/report/rtpl-test-1").status_code == 200

    # Conversation CRUD + Archive + Restore (against a real bound repository)
    repo_resp = client.post(
        "/api/repos",
        json={"name": "conv-repo", "type": "Local Git", "address": str(sample_local_git_repo)},
    )
    assert repo_resp.status_code == 200
    repo_id = repo_resp.json()["repo"]["id"]

    conv = client.post("/api/conversations", json={"repoId": repo_id, "title": "测试对话"}).json()
    renamed = client.patch(f"/api/conversations/{conv['id']}", json={"title": "重命名对话", "pinned": True})
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "重命名对话"
    assert renamed.json()["pinned"] is True

    assert client.post(f"/api/conversations/{conv['id']}/archive").status_code == 200
    assert client.post(f"/api/archive/chats/{conv['id']}/restore").status_code == 200
    assert client.delete(f"/api/conversations/{conv['id']}").status_code == 200


def test_attachment_security_and_skills_discovery(
    client: TestClient,
    isolated_env: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
):
    # Path traversal attempt in repoId must stay strictly inside workspaces_dir
    resp = client.post(
        "/api/attachments",
        data={"repoId": "../../escape-attempt"},
        files={"file": ("spec.md", b"# Spec\nOrder idempotency required.", "text/markdown")},
    )
    assert resp.status_code == 200
    att = resp.json()
    assert att["kind"] == "md"
    # Verify no file escaped outside isolated workspaces dir
    saved_files = list(isolated_env["workspaces"].rglob("*spec.md"))
    assert len(saved_files) == 1
    assert isolated_env["workspaces"].resolve() in saved_files[0].resolve().parents

    # Oversized upload must be rejected with HTTP 413
    monkeypatch.setattr(settings, "max_upload_bytes", 16)
    too_big = client.post(
        "/api/attachments",
        data={"repoId": "repo-1"},
        files={"file": ("big.txt", b"0123456789abcdef_overflow", "text/plain")},
    )
    assert too_big.status_code == 413

    # Verify automatic .skills/*/SKILL.md discovery
    custom_skill_dir = isolated_env["skills"] / "custom-audit"
    custom_skill_dir.mkdir(parents=True, exist_ok=True)
    (custom_skill_dir / "SKILL.md").write_text(
        "---\nname: custom-audit\ndescription: Custom security audit rule\n---\n# Body\n",
        encoding="utf-8",
    )
    discovered = scan_skills()
    assert any(s["id"] == "custom-audit" and "Custom security audit" in (s["desc"] or "") for s in discovered)
