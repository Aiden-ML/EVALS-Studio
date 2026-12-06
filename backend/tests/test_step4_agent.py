"""Comprehensive pytest suite for Step 4: L1 hard router, typed Agent loop, Completion Verifier, and Chat SSE."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.capabilities.base import CapabilityResult, EvalContext, ModelEndpoint
from app.core.agent_router import parse_agent_request
from app.database import Base
from app.engines.agent_loop_engine import EvalAgentDeps, run_autonomous_agent_loop
from app.models_db import AttachmentDB, EvalTemplateDB, ReportTemplateDB


def test_l1_deterministic_router_parses_template_skills_commit_report_and_attachments(
    isolated_env: dict[str, Path],
    tmp_path: Path,
):
    # Create a real workspace skill file inside isolated skills_dir
    sk_dir = isolated_env["skills"] / "security-audit"
    sk_dir.mkdir(parents=True, exist_ok=True)
    (sk_dir / "SKILL.md").write_text("# Security Audit\nAlways check IDOR and SQLi.", encoding="utf-8")

    db_file = tmp_path / "router_test.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    db = sf()
    try:
        db.add(
            EvalTemplateDB(
                id="etpl-fast",
                name="PR 快速门禁",
                enabled=True,
                eval_mode="同步评测",
                layers_json=json.dumps([["cap-lint", "cap-sca"], ["cap-fact"]]),
                bound_report_template_id="rtpl-1",
            )
        )
        db.add(ReportTemplateDB(id="rtpl-1", name="默认诊断单", enabled=True, markdown="# 1"))
        db.add(ReportTemplateDB(id="rtpl-custom", name="版本全量验收报告", enabled=True, markdown="# 2"))
        db.add(
            AttachmentDB(
                id="att-mine",
                repo_id="repo-1",
                name="prd.md",
                size_label="1KB",
                kind="md",
                file_path="/tmp/prd.md",
                extracted_text="AC-1: 余额不可扣为负数",
            )
        )
        db.add(
            AttachmentDB(
                id="att-other-repo",
                repo_id="repo-2",
                name="secret.md",
                size_label="1KB",
                kind="md",
                file_path="/tmp/secret.md",
                extracted_text="SHOULD_NOT_LEAK",
            )
        )
        db.commit()

        # 1. Fixed template + skill + report override + commit pin + scoped attachments
        intent = parse_agent_request(
            db,
            user_text="@PR 快速门禁 /security-audit 检查 #a1b2c3d 输出《版本全量验收报告》",
            repo_id="repo-1",
            attachment_ids=["att-mine", "att-other-repo"],
        )
        assert intent.route_mode == "fixed_template"
        assert intent.requires_evaluation is True
        assert intent.matched_eval_template is not None
        assert intent.matched_eval_template.layers == [["cap-lint", "cap-sca"], ["cap-fact"]]
        assert intent.report_template_id == "rtpl-custom"
        assert intent.commit_sha == "a1b2c3d"
        assert "security-audit" in intent.matched_skill_names
        assert "IDOR" in "\n".join(intent.skills_instructions)
        assert "余额不可扣为负数" in intent.requirements_text
        assert "SHOULD_NOT_LEAK" not in intent.requirements_text

        # 2. Pure read-only Q&A -> autonomous_loop with requires_evaluation=False
        qa_intent = parse_agent_request(db, user_text="解释一下上次改了哪几个文件", repo_id="repo-1")
        assert qa_intent.route_mode == "autonomous_loop"
        assert qa_intent.requires_evaluation is False

        # 3. Open evaluation request -> autonomous_loop with requires_evaluation=True
        eval_intent = parse_agent_request(db, user_text="帮我扫描一下有没有安全漏洞和依赖 CVE", repo_id="repo-1")
        assert eval_intent.route_mode == "autonomous_loop"
        assert eval_intent.requires_evaluation is True
    finally:
        db.close()
        eng.dispose()


@pytest.mark.asyncio
async def test_agent_loop_completion_verifier_and_model_retry_self_correction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    db_file = tmp_path / "loop_verifier.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    async def _fast_exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        return CapabilityResult(
            capability_id=cap_id,
            capability_name="供应链安全扫描",
            status="PASS",
            duration_ms=42,
            summary="真实扫描完成：0 个已知 CVE",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fast_exec)

    turn_counter = {"n": 0}
    saw_verifier_retry = {"yes": False}
    saw_invalid_cap_retry = {"yes": False}

    def _scripted_model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        turn_counter["n"] += 1
        # Inspect incoming retry prompts from Completion Verifier and Tool ModelRetry
        serialized = str(messages)
        if "完成门禁拒绝" in serialized:
            saw_verifier_retry["yes"] = True
        if "未注册的原子能力 ID" in serialized:
            saw_invalid_cap_retry["yes"] = True

        if turn_counter["n"] == 1:
            # Attempt to hallucinate conclusion without calling run_eval_pipeline -> MUST be rejected!
            return ModelResponse(parts=[TextPart("我觉得没问题，全部通过！")])
        if turn_counter["n"] == 2:
            # Call run_eval_pipeline with an invalid capability ID -> MUST trigger ModelRetry!
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="run_eval_pipeline",
                        args={"layers": [["cap-fake-999"]], "task_name": "非法能力自纠错"},
                        tool_call_id="call-1",
                    )
                ]
            )
        if turn_counter["n"] == 3:
            # Self-correct with a real capability ID
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="run_eval_pipeline",
                        args={"layers": [["cap-sca"]], "task_name": "Agent 自主供应链评测"},
                        tool_call_id="call-2",
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("已完成真实供应链评测，检出 0 个已知 CVE。")])

    emitted: list[tuple[str, dict[str, Any]]] = []
    deps = EvalAgentDeps(
        session_factory=sf,
        repo_id="repo-demo",
        repo_name="demo",
        repo_type="Local Git",
        repo_address=str(tmp_path),
        branch="main",
        commit_sha="HEAD",
        primary_model=ModelEndpoint(name="test-model", provider="deepseek", api_key="dummy"),
        candidate_models=[],
        requires_evaluation=True,
        emit=lambda ev, data: emitted.append((ev, data)),
    )

    res = await run_autonomous_agent_loop(
        user_prompt="帮我检测依赖有没有 CVE 漏洞",
        history_messages=[],
        deps=deps,
        model_override=FunctionModel(_scripted_model),
    )
    eng.dispose()

    assert saw_verifier_retry["yes"] is True
    assert saw_invalid_cap_retry["yes"] is True
    assert res["task_id"] is not None
    assert "0 个已知 CVE" in res["answer"]
    assert any(ev == "stages" for ev, _ in emitted)


@pytest.mark.asyncio
async def test_agent_loop_read_file_path_traversal_guard_and_readonly_qa(
    sample_local_git_repo: Path,
    tmp_path: Path,
):
    from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    db_file = tmp_path / "qa_guard.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    step = {"n": 0}
    saw_traversal_block = {"yes": False}

    def _qa_model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        step["n"] += 1
        if "安全拦截" in str(messages):
            saw_traversal_block["yes"] = True
        if step["n"] == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="read_repo_file",
                        args={"relative_path": "../../outside.txt"},
                        tool_call_id="c-1",
                    )
                ]
            )
        if step["n"] == 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="read_repo_file",
                        args={"relative_path": "service.py", "start_line": 1, "end_line": 20},
                        tool_call_id="c-2",
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("`service.py` 中的 `deduct` 函数已增加余额不足校验。")])

    deps = EvalAgentDeps(
        session_factory=sf,
        repo_id="repo-local",
        repo_name="sample",
        repo_type="Local Git",
        repo_address=str(sample_local_git_repo),
        branch="feat/guard",
        commit_sha="HEAD",
        primary_model=ModelEndpoint(name="test-model", provider="deepseek", api_key="dummy"),
        candidate_models=[],
        requires_evaluation=False,
    )

    res = await run_autonomous_agent_loop(
        user_prompt="解释一下 service.py 的逻辑",
        history_messages=[],
        deps=deps,
        model_override=FunctionModel(_qa_model),
    )
    eng.dispose()

    assert saw_traversal_block["yes"] is True
    assert res["task_id"] is None
    assert "deduct" in res["answer"]


def test_agent_chat_stream_fixed_template_fast_path_and_persistence(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    async def _fast_exec(cap_id: str, ctx: EvalContext, *, timeout_sec: float = 120.0) -> CapabilityResult:
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="PASS",
            duration_ms=25,
            summary=f"{cap_id} passed cleanly",
        )

    async def _fake_summary_llm(**_kwargs):
        return {
            "ok": True,
            "content": "### 固定模板评测总结\n全部阶段检查通过，可安全合入。",
            "reasoning": "已核对全部阶段结果无拦截项。",
            "latencyMs": 30,
            "usage": {},
            "model": "deepseek-flash",
            "error": None,
        }

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fast_exec)
    monkeypatch.setattr("app.routers.agent.chat_completion", _fake_summary_llm)

    with client:
        # 1. Bind repo & create conversation + fixed eval template
        repo_res = client.post(
            "/api/repos",
            json={"name": "agent-demo", "type": "Local Git", "address": str(sample_local_git_repo)},
        )
        repo_id = repo_res.json()["repo"]["id"]
        conv_res = client.post("/api/conversations", json={"repoId": repo_id, "title": "新建评测对话"})
        conv_id = conv_res.json()["id"]

        tpl_res = client.put(
            "/api/templates/eval/etpl-smoke",
            json={
                "id": "etpl-smoke",
                "name": "极速冒烟模板",
                "tags": ["冒烟"],
                "desc": "双层冒烟",
                "enabled": True,
                "hierarchyMode": "2级",
                "inheritChatModel": True,
                "primaryModel": "",
                "candidateModels": [],
                "evalMode": "同步评测",
                "layers": [["cap-lint", "cap-sca"], ["cap-fact"]],
                "boundReportTemplateId": "rtpl-1",
            },
        )
        assert tpl_res.status_code == 200

        # 2. Boundary checks: 400 on blank input, 404 on unknown conversation
        assert client.post("/api/agent/chat/stream", json={"conversationId": conv_id, "message": "   "}).status_code == 400
        assert (
            client.post("/api/agent/chat/stream", json={"conversationId": "conv-404", "message": "hi"}).status_code
            == 404
        )

        # 3. Stream fixed-template execution via SSE
        events: list[str] = []
        done_payload: dict[str, Any] = {}
        cur_ev = ""
        with client.stream(
            "POST",
            "/api/agent/chat/stream",
            json={
                "conversationId": conv_id,
                "repoId": repo_id,
                "message": "@极速冒烟模板 帮我跑一下最新提交",
            },
        ) as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]
            for line in resp.iter_lines():
                if line.startswith("event: "):
                    cur_ev = line.removeprefix("event: ").strip()
                    events.append(cur_ev)
                elif line.startswith("data: ") and cur_ev == "done":
                    done_payload = json.loads(line.removeprefix("data: "))

        assert "init" in events
        assert "thinking" in events
        assert "stages" in events
        assert "content_delta" in events
        assert "done" in events
        assert done_payload["routeMode"] == "fixed_template"
        assert done_payload["assistantMessage"]["role"] == "agent"
        assert done_payload["assistantMessage"]["reportCard"]["verdict"] == "PASS 通过"
        assert done_payload["task"]["driver"] == "Agent"

        # 4. Confirm conversation messages persisted in SQLite via /api/bootstrap
        boot = client.get("/api/bootstrap").json()
        saved_conv = next(c for c in boot["conversations"] if c["id"] == conv_id)
        assert len(saved_conv["messages"]) == 2
        assert saved_conv["messages"][0]["role"] == "user"
        assert saved_conv["messages"][1]["role"] == "agent"
        assert "固定模板评测总结" in saved_conv["messages"][1]["content"]
