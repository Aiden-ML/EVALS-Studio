"""Comprehensive offline pytest suite for Agent HITL Steering Message Queue, Approval Gate, and Cancellation."""

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.capabilities.base import CapabilityResult, ModelEndpoint
from app.core.hitl_manager import hitl_manager
from app.database import Base
from app.engines.agent_loop_engine import EvalAgentDeps, run_autonomous_agent_loop


@pytest.mark.asyncio
async def test_hitl_steering_queue_midrun_injection_withdrawal_and_late_retry(
    sample_local_git_repo: Path,
    tmp_path: Path,
):
    from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    db_file = tmp_path / "hitl_queue.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    emitted: list[tuple[str, dict[str, Any]]] = []
    sess = hitl_manager.start_session(
        conversation_id="conv-hitl-1",
        require_approval=False,
        emit=lambda ev, data: emitted.append((ev, data)),
    )

    turn = {"n": 0}
    saw_steering_in_tool = {"yes": False}
    saw_late_steering_retry = {"yes": False}
    saw_withdrawn_msg = {"yes": False}

    def _model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        turn["n"] += 1
        serialized = str(messages)
        if "重点检查 deduct 余额边界" in serialized:
            saw_steering_in_tool["yes"] = True
        if "撤回测试指令" in serialized:
            saw_withdrawn_msg["yes"] = True
        if "补一句回滚建议" in serialized:
            saw_late_steering_retry["yes"] = True

        if turn["n"] == 1:
            # Queue two steering messages before tool executes; withdraw the first one!
            m1 = hitl_manager.enqueue_message(sess.run_id, "撤回测试指令")
            hitl_manager.enqueue_message(sess.run_id, "重点检查 deduct 余额边界")
            assert hitl_manager.withdraw_message(sess.run_id, m1.id) is True
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="read_repo_file",
                        args={"relative_path": "service.py", "start_line": 1, "end_line": 20},
                        tool_call_id="c-read-1",
                    )
                ]
            )
        if turn["n"] == 2:
            # Queue a late-arrival steering note just before final answer -> validate_completion must ModelRetry!
            hitl_manager.enqueue_message(sess.run_id, "请在结尾补一句回滚建议")
            return ModelResponse(parts=[TextPart("已检查 service.py 的 deduct 余额边界。")])
        return ModelResponse(parts=[TextPart("已检查 deduct 余额边界，并补充回滚建议：保留旧版本镜像随时回切。")])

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
        run_id=sess.run_id,
        emit=lambda ev, data: emitted.append((ev, data)),
    )

    try:
        res = await run_autonomous_agent_loop(
            user_prompt="查看 service.py 逻辑",
            history_messages=[],
            deps=deps,
            model_override=FunctionModel(_model),
        )
    finally:
        hitl_manager.finish_session(sess.run_id, "completed")
        eng.dispose()

    assert saw_withdrawn_msg["yes"] is False
    assert saw_steering_in_tool["yes"] is True
    assert saw_late_steering_retry["yes"] is True
    assert "回滚建议" in res["answer"]
    assert res["consumed_steering"] == ["重点检查 deduct 余额边界", "请在结尾补一句回滚建议"]
    assert any(ev == "queue_consumed" for ev, _ in emitted)


@pytest.mark.asyncio
async def test_hitl_approval_gate_reject_adapt_and_approve_with_edited_layers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    db_file = tmp_path / "hitl_approval.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    executed_caps: list[str] = []

    async def _fast_exec(cap_id: str, *_args, **_kwargs) -> CapabilityResult:
        executed_caps.append(cap_id)
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="PASS",
            duration_ms=20,
            summary=f"{cap_id} passed",
        )

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fast_exec)

    approval_events: list[dict[str, Any]] = []
    sess = hitl_manager.start_session(
        conversation_id="conv-hitl-2",
        require_approval=True,
        emit=lambda ev, data: approval_events.append(data) if ev == "approval_required" else None,
    )

    turn = {"n": 0}
    saw_rejection_reason = {"yes": False}

    def _model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        turn["n"] += 1
        if "不要跑压测" in str(messages):
            saw_rejection_reason["yes"] = True

        if turn["n"] == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="run_eval_pipeline",
                        args={"layers": [["cap-perf"]], "task_name": "首次压测计划"},
                        tool_call_id="c-apr-1",
                    )
                ]
            )
        if turn["n"] == 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="run_eval_pipeline",
                        args={"layers": [["cap-sca"]], "task_name": "调整后供应链计划"},
                        tool_call_id="c-apr-2",
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("已按人工审批后的能力组合完成评测，全部通过。")])

    # Background human responder: reject 1st proposal, approve 2nd with edited layers!
    async def _human_operator() -> None:
        # Wait for 1st approval request
        for _ in range(100):
            if len(approval_events) >= 1:
                break
            await asyncio.sleep(0.02)
        hitl_manager.resolve_approval(
            sess.run_id,
            approval_id=approval_events[0]["id"],
            decision="reject",
            note="不要跑压测，改扫供应链",
        )
        # Wait for 2nd approval request
        for _ in range(100):
            if len(approval_events) >= 2:
                break
            await asyncio.sleep(0.02)
        hitl_manager.resolve_approval(
            sess.run_id,
            approval_id=approval_events[1]["id"],
            decision="approve",
            note="顺便加上静态规范检查",
            edited_layers=[["cap-lint", "cap-sca"]],
        )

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
        run_id=sess.run_id,
        require_approval=True,
        approval_timeout_sec=10.0,
        emit=lambda ev, data: approval_events.append(data) if ev == "approval_required" else None,
    )

    human_task = asyncio.create_task(_human_operator())
    try:
        res = await run_autonomous_agent_loop(
            user_prompt="帮我评测这个仓库",
            history_messages=[],
            deps=deps,
            model_override=FunctionModel(_model),
        )
        await human_task
    finally:
        hitl_manager.finish_session(sess.run_id, "completed")
        eng.dispose()

    assert len(approval_events) == 2
    assert saw_rejection_reason["yes"] is True
    assert set(executed_caps) == {"cap-lint", "cap-sca"}
    assert "cap-perf" not in executed_caps
    assert res["task_id"] is not None


def test_hitl_rest_sse_approval_queue_and_cancel_boundaries(
    client: TestClient,
    sample_local_git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    captured_summary_prompts: list[str] = []

    async def _fast_exec(cap_id: str, *_args, **_kwargs) -> CapabilityResult:
        await asyncio.sleep(0.02)
        return CapabilityResult(
            capability_id=cap_id,
            capability_name=cap_id,
            status="PASS",
            duration_ms=15,
            summary=f"{cap_id} ok",
        )

    async def _fake_summary_llm(**kwargs):
        captured_summary_prompts.append(str(kwargs.get("messages") or ""))
        return {
            "ok": True,
            "content": "### HITL 审批后总结\n已按人工插队要求补充上线检查清单。",
            "reasoning": "",
            "latencyMs": 10,
            "usage": {},
            "model": "deepseek-flash",
            "error": None,
        }

    monkeypatch.setattr("app.core.orchestrator.execute_capability", _fast_exec)
    monkeypatch.setattr("app.routers.agent.chat_completion", _fake_summary_llm)

    # Boundary 404 checks
    assert client.get("/api/agent/runs/nonexistent").status_code == 404
    assert client.post("/api/agent/runs/nonexistent/queue", json={"message": "hi"}).status_code == 404
    assert client.post("/api/agent/runs/nonexistent/cancel").status_code == 404

    with client:
        repo_resp = client.post(
            "/api/repos",
            json={"name": "hitl-repo", "type": "Local Git", "address": str(sample_local_git_repo)},
        )
        assert repo_resp.status_code == 200
        repo_id = repo_resp.json()["repo"]["id"]
        conv_id = repo_resp.json()["conversation"]["id"]

        tpl_resp = client.put(
            "/api/templates/eval/etpl-hitl-smoke",
            json={
                "id": "etpl-hitl-smoke",
                "name": "HITL冒烟模板",
                "tags": ["HITL"],
                "desc": "用于审批与排队测试",
                "enabled": True,
                "hierarchyMode": "2级",
                "inheritChatModel": True,
                "primaryModel": "deepseek-flash",
                "candidateModels": ["deepseek-flash"],
                "evalMode": "同步评测",
                "layers": [["cap-lint"]],
                "boundReportTemplateId": "rtpl-1",
            },
        )
        assert tpl_resp.status_code == 200

        # 1. Stream with requireApproval=True -> enqueue steering note -> approve -> verify done
        events: list[str] = []
        run_id_box: dict[str, str] = {}
        done_payload: dict[str, Any] = {}

        with client.stream(
            "POST",
            "/api/agent/chat/stream",
            json={
                "conversationId": conv_id,
                "repoId": repo_id,
                "message": "按 @HITL冒烟模板 执行",
                "requireApproval": True,
            },
        ) as resp:
            assert resp.status_code == 200
            cur_ev = ""
            for line in resp.iter_lines():
                if line.startswith("event: "):
                    cur_ev = line.removeprefix("event: ").strip()
                    events.append(cur_ev)
                elif line.startswith("data: "):
                    data = json.loads(line.removeprefix("data: "))
                    if cur_ev == "init":
                        run_id_box["id"] = data["runId"]
                    elif cur_ev == "approval_required":
                        rid = run_id_box["id"]
                        apr_id = data["id"]

                        def _act(r: str = rid, a: str = apr_id) -> None:
                            # Reject invalid edited capability ID first (400)
                            bad_apr = client.post(
                                f"/api/agent/runs/{r}/approval",
                                json={"approvalId": a, "decision": "approve", "editedLayers": [["cap-invalid"]]},
                            )
                            assert bad_apr.status_code == 400
                            # Enqueue a live steering note
                            q_res = client.post(
                                f"/api/agent/runs/{r}/queue",
                                json={"message": "总结里请补充上线检查清单"},
                            )
                            assert q_res.status_code == 200
                            # Approve execution
                            ok_apr = client.post(
                                f"/api/agent/runs/{r}/approval",
                                json={"approvalId": a, "decision": "approve", "note": "同意执行"},
                            )
                            assert ok_apr.status_code == 200

                        threading.Thread(target=_act, daemon=True).start()
                    elif cur_ev == "done":
                        done_payload = data

        assert "init" in events
        assert "approval_required" in events
        assert "approval_resolved" in events
        assert "queue_updated" in events
        assert "done" in events
        assert "上线检查清单" in done_payload["assistantMessage"]["content"]
        assert any("上线检查清单" in p for p in captured_summary_prompts)

        # 2. Verify cancel during waiting_approval terminates cleanly with `cancelled` event
        cancel_events: list[str] = []
        cancel_run_id: dict[str, str] = {}
        with client.stream(
            "POST",
            "/api/agent/chat/stream",
            json={
                "conversationId": conv_id,
                "repoId": repo_id,
                "message": "按 @HITL冒烟模板 再跑一次",
                "requireApproval": True,
            },
        ) as resp2:
            assert resp2.status_code == 200
            cur_ev = ""
            for line in resp2.iter_lines():
                if line.startswith("event: "):
                    cur_ev = line.removeprefix("event: ").strip()
                    cancel_events.append(cur_ev)
                elif line.startswith("data: "):
                    data = json.loads(line.removeprefix("data: "))
                    if cur_ev == "init":
                        cancel_run_id["id"] = data["runId"]
                    elif cur_ev == "approval_required":
                        rid = cancel_run_id["id"]
                        threading.Thread(
                            target=lambda r=rid: client.post(f"/api/agent/runs/{r}/cancel"),
                            daemon=True,
                        ).start()

        assert "approval_required" in cancel_events
        assert "cancelled" in cancel_events
